# ELFパッカーを作ってみた

## はじめに

この記事では，自作したELFパッカーについて書きます．パッカーとは，実行ファイルの中身を暗号化や圧縮して埋め込み，実行時に元へ戻してから動かすプログラムのことです．

パッカーというと，WindowsのPEを対象にしたもののイメージが強く，UPXやThemidaなどのソフトウェアも多いです．対してLinuxのELFを対象にしたものはよく知られたものがUPXくらいで，マルウェアで使われる例もPEに比べて少ない印象があります．そこで勉強を兼ねて，ELFを対象にしたパッカーを自分で作ってみました．

## ELFの基礎

パッカーを作るうえで必要になるELFの知識を，先に整理しておきます．

セクションはリンク時の単位で，`.text`・`.data`・`.rodata`などに分かれます．一方のセグメントは実行時にメモリへロードされる単位で，プログラムヘッダに記述されています．実行時に使われるのはこのプログラムヘッダ（セグメント）のほうで，セクションヘッダは使われません．各PT_LOADセグメントは仮想アドレス・ファイル内サイズ・メモリ上サイズ・権限を持っており，今回のパッカーが変換・復元するのもこのPT_LOADセグメントです．スタブもこの情報だけを頼りにメモリを組み直します．実行コードの入る`.text`セクションは，このPT_LOADセグメントの中に含まれています．

もう一つ押さえておきたいのがentry pointで，プログラムが最初に実行を始めるアドレスを指します．パッカーは元の`e_entry`をOEPとして保存しておき，新しいバイナリではこの代わりにスタブが最初に動くようにします．

## パッカーの動き

パッカーの動きは2つのステップに分かれます．

**パック時**　ツールがバイナリを加工します．各PT_LOADセグメントの中身をXORで変換し，元のentry point（OEP）とセグメント情報を復号用スタブに渡します．そのうえで変換済みデータごとスタブをアセンブルし，新しいバイナリとして出力します．

**実行時**　加工済みバイナリが自分で元に戻します．まずスタブが動き，各セグメントを元の仮想アドレスにmmapで確保してから，変換済みデータをその場でXOR復号します．最後にmprotectで元の権限に戻し，OEPへジャンプします．

![パック前後の構造](img/pack-structure.svg)

左が元のELF，右がパック後のバイナリ．エントリがスタブに移り，元のコードは暗号化してペイロードに入ります．

![実行時の流れ](img/runtime-flow.svg)

実行時はこの流れを各セグメントで回し，最後にOEPへジャンプします．

※上の図はClaudeで作成しました．

## パック側の実装

Rustで書き，ELFの読み書きにはelfクレートを使いました．

手順

1. 対象のELFを読み，PT_LOADセグメントを集めます．各セグメントの`p_vaddr`・`p_offset`・`p_filesz`・`p_memsz`・権限フラグを控えます．
2. 各セグメントのファイル内容を1バイト鍵（0x42）のXORで変換します．
3. 元の`e_entry`・変換済みデータ・セグメント表・鍵を1つのペイロードにまとめます．
4. そのペイロードを埋め込んだスタブをアセンブルし，新しいバイナリとして書き出します．

実際のmain関数は次のようになります．

```rust
fn main() -> anyhow::Result<()> {
    let args = Args::parse();

    let (input, output) = parse_args(args).unwrap_or_else(|e| e.exit());

    let data = fs::read(input)?;
    let file = ElfBytes::<AnyEndian>::minimal_parse(&data)?;

    let segments = file
        .segments()
        .unwrap()
        .iter()
        .filter(|phdr| phdr.p_type == PT_LOAD)
        .collect::<Vec<_>>();

    let mut payload = Vec::new();
    let e_entry = file.ehdr.e_entry;
    payload.extend_from_slice(&e_entry.to_le_bytes());
    for phdr in &segments {
        let start = phdr.p_offset as usize;
        let end = start + phdr.p_filesz as usize;
        let seg_data = &data[start..end];
        payload.extend_from_slice(&encode(seg_data, KEY));
    }

    let segs: Vec<(u64, u64, u64, u64)> = segments
        .iter()
        .map(|phdr| {
            (
                phdr.p_vaddr,
                phdr.p_filesz,
                phdr.p_memsz,
                phdr_to_prot(phdr.p_flags),
            )
        })
        .collect();

    let asm = build_meta_asm("stub.s", KEY, &segs, &payload)?;
    build_from_asm(&asm, &output)?;

    Ok(())
}
```

本来なら，プレースホルダーを入れたスタブを一度アセンブルしておき，そのバイナリにペイロードを書き込んでパック済みバイナリに仕上げます．今回は簡単のため，ペイロードを埋め込んだアセンブリを都度作ってアセンブルし直しています．

## スタブの実装

スタブは起動直後に動く小さなコードで，やることは4つです．

1. 各セグメントを元の仮想アドレスに`mmap`でRWとして確保します
2. 埋め込んだデータをXORで復号し，そのアドレスへ書き込みます
3. `mprotect`で元の権限に戻します
4. OEPへジャンプします

制約として，スタブはlibcを呼び出すことができず，直接syscallする必要があります．今回のスタブは絶対アドレスで書いているので位置独立ではなく，固定アドレス前提のno-PIEバイナリでしか動きません．

スタブ本体の実装は次のとおりです．

```asm
.section .text
.globl _start
_start:
    mov $meta_segments, %rbx
    mov meta_num_segments, %r12

    # payload開始位置 = meta_segments + num_segments*32 + entry_point(8)
    mov %r12, %r13
    shl $5, %r13          # r13 = num_segments * 32
    add $meta_segments, %r13
    add $8, %r13          # r13 = payloadの先頭アドレス

.loop:
    test %r12, %r12
    jz .done

    mov (%rbx), %rdi    # target_vaddr
    mov 16(%rbx), %r8   # memsz

    mov %rdi, %r15
    and $-0x1000, %r15  # ページ境界に切り下げる

    mov %rdi, %rsi
    add %r8, %rsi
    sub %r15, %rsi

    # mmap(target_vaddr, memsz, PROT_READ|PROT_WRITE, MAP_FIXED|MAP_PRIVATE|MAP_ANONYMOUS, -1, 0)
    mov $9, %rax
    mov %r15, %rdi
    mov $3, %rdx
    mov $0x32, %r10
    mov $-1, %r8
    xor %r9, %r9
    syscall

    mov 8(%rbx), %rcx
    mov (%rbx), %r14

.decode:
    test %rcx, %rcx
    jz .decode_done
    movb (%r13), %al
    xor meta_key, %al
    movb %al, (%r14)
    inc %r13
    inc %r14
    dec %rcx

    jmp .decode

.decode_done:
    # mprotect(target_vaddr, memsz, PROT_READ|PROT_EXEC)
    mov $0x0a, %rax
    mov %r15, %rdi
    mov 16(%rbx), %rsi
    mov 24(%rbx), %rdx
    syscall

    add $32, %rbx
    dec %r12
    jmp .loop


.done:
    mov (%rbx), %rax    # rbx = entry_point
    jmp *%rax
```

OEPはペイロード先頭に置き，全セグメントを復元してから`jmp *%rax`で絶対アドレスへ飛びます．

## 動かしてみる

パックしたバイナリが元どおり動くこと，そしてパック後は中身が読めないことを確かめます．

まず対象となる，世界に挨拶するアセンブリを，静的リンクのno-PIEでビルドします．

```bash
as greet.s -o greet.o && ld greet.o -o greet
```

![パックから実行](img/run.gif)

無事セグフォせず実行することができました！

次に，objdumpでパック前後を比べます．

**パック前**　`objdump -D greet`

```
0000000000401000 <_start>:
  401000:       48 c7 c0 01 00 00 00    mov    $0x1,%rax
  401007:       48 c7 c7 01 00 00 00    mov    $0x1,%rdi
  40100e:       48 c7 c6 30 30 40 00    mov    $0x403030,%rsi
  401015:       48 c7 c2 0e 00 00 00    mov    $0xe,%rdx
  40101c:       0f 05                   syscall
  40101e:       48 c7 c0 3c 00 00 00    mov    $0x3c,%rax
  401025:       48 31 ff                xor    %rdi,%rdi
  401028:       0f 05                   syscall
```

**パック後**　`objdump -D packed_greet`

```
000000000080113b <meta_payload>:
  80113b:       00 10                   add    %dl,(%rax)
  80113d:       40 00 00                rex add %al,(%rax)
  801140:       00 00                   add    %al,(%rax)
  801142:       00 3d 07 0e 04 40       add    %bh,0x40040e07(%rip)        # 40841f4f <__bss_start+0x4003ef4f>
  801148:       43                      rex.XB
  801149:       43                      rex.XB
  80114a:       42                      rex.X
  80114b:       42                      rex.X
  80114c:       42                      rex.X
  80114d:       42                      rex.X
  80114e:       42                      rex.X
  80114f:       42                      rex.X
  801150:       42                      rex.X
  801151:       42                      rex.X
  801152:       42                      rex.X
  801153:       40                      rex
  801154:       42 7c 42                rex.X jl 801199 <meta_payload+0x5e>
  ...（以下、ペイロードのぶんだけ同様に続く）
```

パック後は元の命令列の面影がなくなり，スタブと暗号化データだけになります．

## 制約

このパッカーは静的リンクかつno-PIEのバイナリしかパックできません．

no-PIEが前提なのは，スタブがPT_LOADを元の仮想アドレスに`MAP_FIXED`で置くからで，アドレスが固定でないPIEには使えません．静的リンクが前提なのは，動的リンクのバイナリが`ld.so`でライブラリを解決してから動くのに対し，スタブはセグメントを並べてOEPへ飛ぶだけで，その解決をしないからです．

動的リンクに完璧に対応するのは想像以上に大変だと分かったので，今回は静的リンク前提に割り切りました．実用性は限られるため，そこは残念なところです．

## 終わりに

これを作っている途中で，何度も恐ろしいセグフォに遭遇しました．レジスタの名前が間違っている程度ならばすぐ直せるのですが，mmapに渡す番地がページ境界に合っていなかったときは，原因の調査から修正までClaudeに助けてもらいました．Claudeさまさまです．

勉強になったことも多くありました．はじめはXORした実行ファイルにスタブをくっつけるだけで動くと思っていましたが，動的リンクのバイナリでは，本体が動き出す前に動的リンカが.soなどの共有ライブラリを解決するため，スタブだけでそこまで面倒を見るのは簡単ではないと分かりました．mmapについても，mallocが中で呼び出している低レイヤーなヒープ確保用のシステムコール程度にしか思っていませんでした．しかし，実際にはmmapはただメモリを確保するだけで，それをヒープとして使えるようにしているのはmallocの方だと知り，かなり衝撃でした．

これはアセンブリを書くたびに思うことですが，ページ境界やレジスタを自分で気にしなくていいだけでも，Cは意外と高級言語だなと感じます．

## 参考

- [Crate elf](https://docs.rs/elf/latest/elf/index.html)
- [elf](https://man7.org/linux/man-pages/man5/elf.5.html)
- [mmap](https://man7.org/linux/man-pages/man2/mmap.2.html)
- [mprotect](https://man7.org/linux/man-pages/man2/mprotect.2.html)
- [Intezer, ELF Malware Analysis 101 Part 2: Initial Analysis](https://research.intezer.com/docs/elf-malware/part2/)
- [How statically linked programs run on Linux](https://eli.thegreenplace.net/2012/08/13/how-statically-linked-programs-run-on-linux)
- [SoK: Deep Packer Inspection: A Longitudinal Study of the Complexity of Run-Time Packers](https://ieeexplore.ieee.org/document/7163053)
- [パッカーを自作した -elfの勉強-](https://attox.hatenablog.com/entry/2018/07/22/221042)
- [パッカーを自作した -コードを書く-](https://attox.hatenablog.com/entry/2018/07/23/223419)

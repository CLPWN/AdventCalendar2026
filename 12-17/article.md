# 同じ URL なのに別オリジン、違う URL なのに同一オリジン？　iframe で試す Origin API

## 1. 親から DOM を読めるのはどっち？

同じページに iframe を二つ置きます。A は親ページとまったく同じ URL を開きますが、`sandbox="allow-scripts"` 付き。B は `src` すら指定していない空の iframe で、URL は `about:blank` です。

```js
if (self === top) {
  const frameA = document.createElement('iframe');
  frameA.id = 'sandboxed-frame';
  frameA.setAttribute('sandbox', 'allow-scripts');
  frameA.src = location.href;
  document.body.append(frameA);

  const frameB = document.createElement('iframe');
  frameB.id = 'blank-frame';
  document.body.append(frameB);
}
```

[検証ページ](index.html) で `self === top` をチェックしているのは、A の中にまた A と B ができてしまうのを防ぐためです。

読み込みが終わってから親側でそれぞれの `contentDocument` を調べると、片方は `Document` が取れて、もう片方は `null` になります。

## 2. `location.origin` と `self.origin`

同一オリジンかどうかを調べるとき、コンソールに `location.origin` と打つことがあると思います。今回はもう1行、`self.origin` も打ってみました。まずは親ページです。

```js
location.origin  // "http://127.0.0.1:33311"
self.origin      // "http://127.0.0.1:33311"
```

どちらも同じ値です。ただ、`location.origin` は URL から求めたオリジンで、`self.origin` は今このコードが動いているウィンドウのオリジンです。この記事では後者を「文書のオリジン」と呼びます。

[Chrome 145](https://developer.chrome.com/release-notes/145?hl=ja) で入った [Origin API](https://html.spec.whatwg.org/multipage/browsers.html#the-origin-interface) を使うと、どちらも `Origin` オブジェクトとして取り出せます。

| 式 | 何のオリジンか | 返り値 |
| --- | --- | --- |
| `location.origin` | 文書のURL | 文字列 |
| `self.origin` | 現在のウィンドウ | 文字列 |
| `Origin.from(location.href)` | 文書のURL | `Origin` オブジェクト |
| `Origin.from(self)` | 現在のウィンドウ | `Origin` オブジェクト |

上の `http://127.0.0.1:33311` のようなオリジン（タプルオリジン）なら、[スキーム、ホスト、ポートが一致するか](https://html.spec.whatwg.org/multipage/browsers.html#same-origin)で同一オリジンかどうか分かります。

厄介なのはもう一種類の **opaque origin** です。別々の opaque origin でも、[文字列にすると全部 `"null"` になります](https://html.spec.whatwg.org/multipage/browsers.html#ascii-serialisation-of-an-origin)。`"null" === "null"` を評価しても、元のオリジンが同じだったのか、文字列にした段階で区別がつかなくなったのかは分かりません。

そこで A と B の中では、`Origin` オブジェクト同士を `isSameOrigin()` で比べました。親では URL と文書のオリジンが一致していたので、比較用に親の URL を Playwright から `parentHref` として渡しています。

```js
const urlOrigin = Origin.from(location.href);
const documentOrigin = Origin.from(self);
const reference = Origin.from(parentHref);
const urlSameAsParent = urlOrigin.isSameOrigin(reference);
const documentSameAsParent = documentOrigin.isSameOrigin(reference);
```

| 親と比べたもの | A（親と同じURL） | B（初期 `about:blank`） |
| --- | --- | --- |
| URL のオリジン | `true` | `false` |
| 文書のオリジン | `false` | `true` |

親と同じなのは、URL で比べると A、文書で比べると B でした。

<details>
<summary>親を含めた実測値と計測コード</summary>

[計測コード](observe.mjs) と [実行結果の JSON](results/20261130T075923160Z-f45d88da/observations.json) です。`.opaque` は、そのオリジンが opaque origin なら `true` を返します。

<!-- observed-table:start -->

実行ID `20261130T075923160Z-f45d88da` · Chromium `148.0.7778.96`

| ケース | `location.origin` | `self.origin` | URL `.opaque` | 文書 `.opaque` | URLと親は同一か | 文書と親は同一か | URLと文書は同一か |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 親自身 | `P` | `P` | `false` | `false` | `true` | `true` | `true` |
| A 同じURL、sandboxあり | `P` | `"null"` | `false` | `true` | `true` | `false` | `false` |
| B 初期 `about:blank` | `"null"` | `P` | `true` | `false` | `false` | `true` | `false` |

`P` はこの回の親のオリジン `http://127.0.0.1:33311` です。

<!-- observed-table:end -->

API の使い方は [Chrome の日本語ガイド](https://developer.chrome.com/docs/modern-web-guidance/guides/security/validate-origins?hl=ja)、対応ブラウザは [MDN の互換性データ](https://github.com/mdn/browser-compat-data/blob/main/api/Origin.json) を参照してください。

</details>

## 3. A の `self.origin` が `"null"` になる理由

A のコンソールで `location.origin` と `self.origin` を見ると、早速違いが出ます。

```js
location.origin  // "http://127.0.0.1:33311"
self.origin      // "null"
```

iframe を作った直後だと、まだ `about:blank` を見ている可能性があります。念のため、`location.href` が親と同じ `http://127.0.0.1:33311/` になって、配信した HTML の見出しが出るまで待ってから測りました。

[HTML Standard の「文書のオリジンを決める手順」](https://html.spec.whatwg.org/multipage/document-sequences.html#determining-the-origin)を読むと、1行目から [sandbox のチェック](https://html.spec.whatwg.org/multipage/browsers.html#sandboxed-origin-browsing-context-flag) があります。

A で許可したのは `allow-scripts` だけです。`allow-same-origin` を付けていないので、この1行目で新しい opaque origin を返して処理が終わります。URL が何だったかを見るところまで行きません。

実際、A の中で `Origin.from(self).opaque` は `true` でした。ついでに、[`new Origin()`](https://html.spec.whatwg.org/multipage/browsers.html#the-origin-interface) で作ったばかりの opaque origin とも比べてみました。

```js
const a = Origin.from(self);
self.origin;                        // "null"
String(a);                          // "[object Origin]"
a.isSameOrigin(Origin.from(self));  // true
a.isSameOrigin(new Origin());       // false
```

[同じ文書から取り直したときだけ `true` になりました](results/20261130T082740992Z/supplement.json)。どちらも opaque origin ですが、`isSameOrigin()` なら区別できます。ちなみに `String(a)` は `Origin` オブジェクト自体を文字列にするので、出てくるのは `"[object Origin]"` です。

## 4. 空っぽの B は親と同一オリジン

B の中でも同じ2行を実行します。

```js
location.origin  // "null"
self.origin      // "http://127.0.0.1:33311"
```

今度は `"null"` が上に来ました。

[`about:blank` という URL からオリジンを求める](https://url.spec.whatwg.org/#concept-url-origin)と opaque origin になります。B で `Origin.from(location.href).opaque` を見ると、確かに `true` でした。

下の `http://127.0.0.1:33311` は親から来ています。B のように `src` も `srcdoc` も `sandbox` も付けずに iframe を作ると、[最初の空の文書は作成元のオリジンを引き継ぎます](https://html.spec.whatwg.org/dev/dom.html#concept-document-origin)。

### 親から文書を読めるのはどちら？

親のコンソールに戻って [`contentDocument`](https://developer.mozilla.org/en-US/docs/Web/API/HTMLIFrameElement/contentDocument) を読んでみます。画面の左が A、右が B です。

![親の Console で contentDocument を読むと、左の A は null、右の B は #document (about:blank) を返す](images/frame-documents.png)

読めたのは右の **B** でした。左の A には親と同じ見出しがしっかり表示されていますが、`contentDocument` は `null` です。`location.origin` が親と一致するほうを選ぶと外れます。

## 5. `localStorage` を試したら、Playwright の起動引数にたどり着いた

もう一つ試したかったのが、同一オリジンのページ同士で `localStorage` を共有できないケースです。

今度は sandbox なしで iframe を二重にしました。左端がトップページ、右端が一番内側の iframe です。変えるのは真ん中だけ。

```text
a.test → a.test → a.test
a.test → b.test → a.test
```

両端のオリジンは `https://a.test` です。外側のページの URL を `topUrl` として、内側で `Origin.from(self).isSameOrigin(Origin.from(topUrl))` を実行すると、どちらの並びでも `true` でした。

外側で `localStorage.setItem("color", "blue")` と書いておき、内側で読んでから `"green"` に書き換えます。最後にもう一度、外側から `color` を読みます。

ところが、[Playwright で測ってみる](storage.mjs)と、どちらの並びでも外側から `"green"` が読めました。

……分離されていません。

[Chrome のドキュメント](https://privacysandbox.google.com/cookies/storage-partitioning) には、ちょうどこの `A → B → A` の例が出てきます。Chrome は保存領域を決めるときに、トップレベルのサイトとフレームのオリジンに加えて、途中に別サイトを挟んだかどうかも見ます。これを記録するのが `ancestor bit` です。ということは、`b.test` を挟んだほうは外側に `"blue"` が残るはずです。

Playwright が Chromium に渡している起動引数を出力してみたら、長い `--disable-features` の途中に、見覚えのある単語が並んでいました。

```text
…MediaRouter,PaintHolding,ThirdPartyStoragePartitioning,Translate…
```

`ThirdPartyStoragePartitioning` が [Playwright 1.60.0 の無効化リスト](https://github.com/microsoft/playwright/blob/v1.60.0/packages/playwright-core/src/server/chromium/chromiumSwitches.ts) に入っています。

試しにこの一項目だけを外して、同じ Chromium `148.0.7778.96` でもう一度実行しました。最初に取れた結果が上の2行、起動引数を変えた後が下の2行です。

<!-- storage-table:start -->

| 起動条件 | 中間のサイト | 内側と外側は同一オリジンか | 内側が最初に読んだ値 | 内側が書いた後に外側が読んだ値 |
| --- | --- | --- | --- | --- |
| Playwright 既定の無効化リスト | `a.test` | `true` | `"blue"` | `"green"` |
| Playwright 既定の無効化リスト | `b.test` | `true` | `"blue"` | `"green"` |
| `ThirdPartyStoragePartitioning` をリストから除外 | `a.test` | `true` | `"blue"` | `"green"` |
| `ThirdPartyStoragePartitioning` をリストから除外 | `b.test` | `true` | `null` | `"blue"` |

<!-- storage-table:end -->

今度は `b.test` を挟んだときだけ、内側で `color` を読むと `null` が返ってきました。さっきの `"null"` と紛らわしいですが、こちらはキーが見つからないときに `getItem()` が返す JavaScript の `null` です。

書き込み後に[両端から読み返す](results/20261130T112245133Z-J4745D/storage.json)と、外側は `"blue"`、内側は `"green"`。同じオリジンで同じキーに書き込んで、両方の値が残りました。

<details>
<summary>測定環境と再現手順</summary>

自動計測には Linux、Node.js `22.23.2`、Playwright `1.60.0`、Chrome Headless Shell `148.0.7778.96` を使いました。記事中の画面は同じバージョンの Chrome for Testing で撮影しました。

この実験では `a.test` と `b.test` の HTML を Playwright で返しています。ケースごとにブラウザコンテキストを作り直すので、前のケースで書いた値は残りません。

`article.md` と同じディレクトリで次のコマンドを実行すると、`results/<実行ID>/` に測定結果の JSON と `table.md` ができます。`measure` が親・A・B の比較、`measure:storage` が `localStorage` の実験です。

```sh
npm ci
npx playwright install chromium
npm run measure
npm run measure:storage
```

親・A・B は新しいブラウザコンテキストで2回測り、[1回目](results/20261130T075923160Z-f45d88da/assessment.json)、[2回目](results/20261130T080008439Z-c9f8299d/assessment.json) ともに3ケースすべて予想どおりでした。空きポートを使うため、[2回目の記録](results/20261130T080008439Z-c9f8299d/observations.json) では親のポート番号が本文と異なります。

</details>

## 6. `postMessage` で届く `"null"` 同士を比べる

冒頭の A に戻ります。親から DOM は読めなくても、A から親に `window.postMessage()` でメッセージを送ることはできます。

A から2通送ってみると、親で受け取った `event.origin` はどちらも `"null"`。この2通の送信元を比べたくて、次のように書くとエラーになります。

```js
Origin.from(event.origin)  // TypeError
```

[`"null"` は URL としてパースできない](https://html.spec.whatwg.org/multipage/browsers.html#dom-origin-from)からです。ところが、この行から `.origin` を消すと、欲しかったオリジンが取れます。

```js
Origin.from(event)
```

[ウィンドウ間の `postMessage()`](https://html.spec.whatwg.org/multipage/web-messaging.html#posting-messages) では、ブラウザが送信時のオリジンをイベントに保持しています。[`MessageEvent` ごと渡す](https://html.spec.whatwg.org/multipage/comms.html#the-messageevent-interface)と、文字列にする前のオリジンを取り出せるわけです。

### A だけを再読み込みして、3通目を送る

ここまでの2通は同じ文書から送っているので、送信元のオリジンを `isSameOrigin()` で比べると `true` です。

親ページは開いたまま、A のコンソールで `location.reload()` を実行しました。同じ HTML がもう一度読み込まれたところで、3通目を送ります。

親で受信するたびに記録した値を、順に `first`、`second`、`third` として比べました。

```js
// 受信時に { source: event.source, origin: Origin.from(event) } を保存
first.source === third.source;             // true
first.origin.isSameOrigin(second.origin);  // true
first.origin.isSameOrigin(third.origin);   // false
```

次の画面の `sameSource` と `sameOrigin` は、それぞれ `event.source` と送信元のオリジンを1通目と比べた結果です。

![親の Console に並ぶ3通の記録。origin はすべて文字列の null、sameSource はすべて true、再読み込み後の3通目だけ sameOrigin が false](images/message-origins.png)

[3通目の右端だけ `false` です](results/20261217T121217022Z-0b1dece4/messages.json)。A を再読み込みしたときに、また sandbox のチェックで新しい opaque origin が割り当てられました。

気になるのはその左隣で、文書もオリジンも変わったのに `sameSource` はずっと `true` のままです。

<details>
<summary>3通の比較表と、DevTools で試す手順</summary>

| 親での比較 | 1通目と2通目 | 1通目と3通目（再読み込み後） |
| --- | --- | --- |
| 受信時に保存した `event.source` は `===` で一致するか | `true` | `true` |
| `event.origin` の文字列 | どちらも `"null"` | どちらも `"null"` |
| `Origin.from(event)` で取り出したオリジンは同じか | `true` | **`false`** |

検証コードのあるディレクトリで `npm start` を実行し、表示されたURLを Chrome 145 以降で開きます。DevTools の Console で実行対象を親ページ（`top`）にして、次のコードを一度だけ実行します。

```js
{
  window.received = [];
  let first;
  addEventListener('message', (event) => {
    if (event.data !== 'origin-lab') return;
    const current = { source: event.source, origin: Origin.from(event) };
    first ??= current;
    received.push({
      message: received.length + 1,
      origin: event.origin,
      sameSource: first.source === current.source,
      sameOrigin: first.origin.isSameOrigin(current.origin),
    });
  });
}
```

実行対象を A（親と同じURLの子フレーム）に切り替え、次の1行を2回実行します。この実験では A のURLが親と同じなので、宛先の親を `location.origin` で指定できます。

```js
parent.postMessage('origin-lab', location.origin);
```

親の `top` に戻り、`received.length` が `2` になったら、A に切り替えて `location.reload()` を実行します。読み込み後、実行対象が A であることを確認し、もう一度だけ `parent.postMessage()` の行を実行します。最後に `top` で次の式を実行すると、3通分の結果が並びます。

```js
console.table(received)
```

一つだけ注意点があります。手元の Chrome Headless Shell では、1通目の `MessageEvent` を取っておいて、A の再読み込み後に `.source` を読み直すと `null` になりました。上のコードで `event.source` を受信時に取り出しているのはそのためです。

確認後はターミナルで `Ctrl+C` を押してサーバーを終了します。

</details>

## 7. `event.source` は何を指していたのか

A からのメッセージを親で受け取ると、`event.source` には親が `iframe.contentWindow` で参照しているのと同じ [`WindowProxy`](https://html.spec.whatwg.org/multipage/nav-history-apis.html#the-windowproxy-exotic-object) が入っています。A を再読み込みしたときに入れ替わったのは、この `WindowProxy` の先にある `Window` と文書です。

たとえば、親が1通目を受け取ってから返事をするまでの間に、A が再読み込みされたとします。受信時に取っておいた `event.source` を使っても、その先にいるのはもう新しい文書です。

`postMessage()` の `targetOrigin` に具体的なオリジンを指定すれば、[配送時にブラウザが照合します](https://html.spec.whatwg.org/multipage/web-messaging.html#posting-messages)。その時点の文書のオリジンと一致しなければ、メッセージは破棄されます。ただ、A のような opaque origin を `"null"` と書いて宛先に指定することはできません。

そもそも、今回の親ページのような普通の HTTP ページを同じ URL で再読み込みしたら、文書が入れ替わってもオリジンは変わりません。「1通目を送ってきた文書にだけ返事をしたい」となると、オリジンの比較だけでは足りません。

## 8. 実際のアプリで起きた話

### MCP Inspector が中継し続けたメッセージ

同じ iframe に送り続けていたら、途中で受け手が変わっていた。そんな事例が、MCP サーバーの開発・検証ツール [MCP Inspector のセキュリティ勧告](https://github.com/modelcontextprotocol/inspector/security/advisories/GHSA-h9j8-vj8g-v3gg)（2026年11月5日公開）に出てきます。

当時の MCP Inspector は、デフォルトで MCP App の文書を sandbox 付き iframe の `srcdoc` に読み込んでいました。iframe が別のページに移動した後も、親側のプロキシがアプリ宛てのメッセージを中継し続けていたため、移動先のページがそのメッセージを受け取れる状態でした。

A から3通送ったときと同じで、`iframe.contentWindow` の参照は変わらず、移動前後のオリジンは文字列にすると両方とも `"null"` です。

[修正版の 2.14.0](https://github.com/modelcontextprotocol/inspector/releases/tag/2.14.0) では、iframe が元の文書から離れようとした時点で中継を打ち切り、iframe ごと取り除くようになりました。

### Altair のプラグイン用ページ

もう一つは、冒頭の A をそのまま別のタブで開くような話です。

[GraphQL クライアントの Altair](https://github.com/altair-graphql/altair/security/advisories/GHSA-752m-7p75-49gf) は、プラグイン用のページを `sandbox="allow-scripts"` 付きの iframe に表示していました。この中でスクリプトが動いても、文書のオリジンは Altair 本体とは別です。

ところが、`sandbox` が付いているのは親ページの `<iframe>` 要素です。プラグイン用ページの URL を別のタブで直接開いたら、その `<iframe>` がそもそもありません。

細工された URL を利用者が直接開いた場合、外部のスクリプトが Altair の配信元オリジンで動き、アプリが `localStorage` に保存したデータも読める可能性がありました。この問題（CVE-2026-110802）は2026年10月16日に公表され、8.5.8 で修正されています。

## 9. まとめ

リンク先の URL なら `Origin.from(link.href)`、今いる文書なら `Origin.from(self)`。ただ、冒頭の二択に答えるだけなら、実は新しい API を使わなくても、親と A と B で `self.origin` を見比べれば済みました。

Origin API を使ってよかったのは、A から届いた3通のほうです。`event.origin` をログに残しても、並ぶのは `"null"`、`"null"`、`"null"`。受信時に `Origin.from(event)` で取っておいたオリジンを比べれば、2通目と3通目の間で変わったことまで分かります。

オリジンを取りたいときに、`Origin.from(event.origin)` から `.origin` を消す。書いてみると、ちょっと不思議な1行です。

## 10. 参考文献・参考URL

### オリジンと iframe の仕様

- WHATWG HTML Standard — [同一オリジンの判定](https://html.spec.whatwg.org/multipage/browsers.html#same-origin)、[オリジンの文字列化](https://html.spec.whatwg.org/multipage/browsers.html#ascii-serialisation-of-an-origin)
- WHATWG HTML Standard — [`Origin` インターフェース](https://html.spec.whatwg.org/multipage/browsers.html#the-origin-interface)、[`Origin.from()` の処理手順](https://html.spec.whatwg.org/multipage/browsers.html#dom-origin-from)
- WHATWG URL Standard — [URL からオリジンを求める手順](https://url.spec.whatwg.org/#concept-url-origin)
- WHATWG HTML Standard — [文書のオリジンを決める手順](https://html.spec.whatwg.org/multipage/document-sequences.html#determining-the-origin)、[sandbox によるオリジンの制限](https://html.spec.whatwg.org/multipage/browsers.html#sandboxed-origin-browsing-context-flag)、[初期 `about:blank` 文書のオリジン](https://html.spec.whatwg.org/dev/dom.html#concept-document-origin)
- WHATWG HTML Standard — [`WindowProxy`](https://html.spec.whatwg.org/multipage/nav-history-apis.html#the-windowproxy-exotic-object)、[`postMessage()` の配送手順](https://html.spec.whatwg.org/multipage/web-messaging.html#posting-messages)、[`MessageEvent` からのオリジンの取得](https://html.spec.whatwg.org/multipage/comms.html#the-messageevent-interface)

### ブラウザの挙動と Playwright の設定

- Chrome for Developers — [Chrome 145 リリースノート](https://developer.chrome.com/release-notes/145?hl=ja)、[ウェブにおけるオリジンとサイトを比較して検証する](https://developer.chrome.com/docs/modern-web-guidance/guides/security/validate-origins?hl=ja)
- MDN Web Docs — [`HTMLIFrameElement.contentDocument`](https://developer.mozilla.org/en-US/docs/Web/API/HTMLIFrameElement/contentDocument)、[Origin API のブラウザ互換性データ](https://github.com/mdn/browser-compat-data/blob/main/api/Origin.json)
- Privacy Sandbox — [Storage Partitioning（入れ子の iframe と ancestor bit）](https://privacysandbox.google.com/cookies/storage-partitioning)
- Microsoft Playwright — [v1.60.0 で Chromium に渡す起動引数（`chromiumSwitches.ts`）](https://github.com/microsoft/playwright/blob/v1.60.0/packages/playwright-core/src/server/chromium/chromiumSwitches.ts)

### セキュリティ勧告と修正情報

- MCP Inspector — [GHSA-h9j8-vj8g-v3gg](https://github.com/modelcontextprotocol/inspector/security/advisories/GHSA-h9j8-vj8g-v3gg)（2026年11月5日公開）、[2.14.0 のリリースノート](https://github.com/modelcontextprotocol/inspector/releases/tag/2.14.0)
- Altair GraphQL Client — [CVE-2026-110802 / GHSA-752m-7p75-49gf](https://github.com/altair-graphql/altair/security/advisories/GHSA-752m-7p75-49gf)（2026年10月16日公開）

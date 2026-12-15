#!/usr/bin/env nix-shell
//! ```cargo
//! [dependencies]
//! anyhow = "1.0.104"
//! clap = { version = "4.6.7", features = ["derive"] }
//! elf = "0.8.0"
//! ```
/*
#!nix-shell -i rust-script -p rustc -p rust-script -p cargo
*/

use std::fmt::Write;
use std::fs;
use std::process::Command;

use clap::error::ErrorKind;
use clap::{CommandFactory, Parser};
use elf::abi::{PF_R, PF_W, PF_X, PT_LOAD};
use elf::endian::AnyEndian;
use elf::ElfBytes;

const KEY: u8 = 0x42;

#[derive(Parser, Debug)]
struct Args {
    /// 入力ファイル
    #[arg(conflicts_with = "input_opt")]
    input_pos: Option<String>,

    /// 出力ファイル
    #[arg(conflicts_with = "output_opt")]
    output_pos: Option<String>,

    /// 入力ファイル
    #[arg(short = 'i', long = "input")]
    input_opt: Option<String>,

    /// 出力ファイル
    #[arg(short = 'o', long = "output")]
    output_opt: Option<String>,
}

fn parse_args(args: Args) -> Result<(String, String), clap::Error> {
    let input = args.input_opt.or(args.input_pos).ok_or_else(|| {
        Args::command().error(ErrorKind::MissingRequiredArgument, "入力ファイルが必要です")
    })?;
    let output = args.output_opt.or(args.output_pos).ok_or_else(|| {
        Args::command().error(ErrorKind::MissingRequiredArgument, "出力ファイルが必要です")
    })?;

    Ok((input, output))
}

fn encode(data: &[u8], encoder: u8) -> Vec<u8> {
    data.iter().map(|d| d ^ encoder).collect()
}

fn phdr_to_prot(p_flags: u32) -> u64 {
    let mut prot = 0;
    if p_flags & PF_R != 0 {
        prot |= 1; // PROT_READ
    }
    if p_flags & PF_W != 0 {
        prot |= 2; // PROT_WRITE
    }
    if p_flags & PF_X != 0 {
        prot |= 4; // PROT_EXEC
    }

    prot
}

fn build_meta_asm(
    template: &str,
    key: u8,
    segments: &[(u64, u64, u64, u64)],
    payload: &[u8],
) -> std::io::Result<String> {
    let mut text = fs::read_to_string(template)?;
    if !text.ends_with('\n') {
        text.push('\n');
    }

    writeln!(text, "meta_num_segments: .quad {}", segments.len()).unwrap();
    writeln!(text, "meta_key: .byte {}", key).unwrap();

    writeln!(text, "meta_segments:").unwrap();
    for &(vaddr, filesz, memsz, prot) in segments {
        writeln!(text, "    .quad {}, {}, {}, {}", vaddr, filesz, memsz, prot).unwrap();
    }

    writeln!(text, "meta_payload:").unwrap();
    for chunk in payload.chunks(16) {
        let bytes: Vec<String> = chunk.iter().map(|b| b.to_string()).collect();
        writeln!(text, "    .byte {}", bytes.join(", ")).unwrap();
    }

    Ok(text)
}

fn build_from_asm(asm: &str, out_path: &str) -> std::io::Result<()> {
    let tmp_dir = std::env::temp_dir();
    let pid = std::process::id();
    let asm_path = tmp_dir.join(format!("stub_{}.s", pid));
    let obj_path = tmp_dir.join(format!("stub_{}.o", pid));

    fs::write(&asm_path, asm)?;

    let status = Command::new("as")
        .arg(&asm_path)
        .arg("-o")
        .arg(&obj_path)
        .status()?;
    if !status.success() {
        return Err(std::io::Error::other(format!(
            "as failed, see {}",
            asm_path.display()
        )));
    }

    let status = Command::new("ld")
        .arg(&obj_path)
        .arg("-Ttext-segment=0x800000")
        .arg("-o")
        .arg(out_path)
        .status()?;
    if !status.success() {
        return Err(std::io::Error::other(format!(
            "ld failed, see {}",
            obj_path.display()
        )));
    }

    let _ = fs::remove_file(&asm_path);
    let _ = fs::remove_file(&obj_path);

    Ok(())
}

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

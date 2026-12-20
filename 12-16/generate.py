
import argparse
import csv
import os
from pathlib import Path
import secrets
import string
import sys
import tempfile


# 名字由来net「全国名字ランキング」2026年10月の上位20位。
FAMILY_NAMES = (
    "佐藤", "鈴木", "高橋", "田中", "伊藤", "渡辺", "山本", "中村", "小林", "加藤",
    "吉田", "山田", "佐々木", "山口", "松本", "井上", "木村", "林", "斎藤", "清水",
)

# 「たまひよ 赤ちゃんの名前ランキング2026」男女各上位20位の表記。
RANKED_GIVEN_NAMES = (
    "朔", "碧", "朝陽", "蓮", "湊", "蒼空", "颯真", "陽翔", "晴", "凪",
    "陽向", "律", "颯", "暖", "琉生", "結翔", "陽", "悠真", "樹", "湊斗",
    "陽葵", "凛", "彩葉", "澪", "琴葉", "陽菜", "翠", "葵", "絃葉", "結菜",
    "美桜", "心陽", "結愛", "結月", "紬", "咲茉", "心晴", "心春", "紬希", "杏",
)
# {生成}名前を1文字ずつに分離
GIVEN_NAME_KANJI = "".join(dict.fromkeys("".join(RANKED_GIVEN_NAMES)))
ALPHANUMERIC = string.ascii_letters + string.digits
COUNT_RANGE = "1〜100,000 の整数"


# {オプション}情報件数指定
def parse_count(value):
    if value.isascii() and value.isdecimal():
        digits = value.lstrip("0")
        if 0 < len(digits) <= 6 and int(digits) <= 100_000:
            return int(digits)
    raise argparse.ArgumentTypeError(f"件数には {COUNT_RANGE} を指定してください。")


# {生成}名の長さを2文字か3文字に決め、漢字を1文字ずつ選ぶ。
def generate_name(_index):
    length = 2 + secrets.randbelow(2)
    given_name = "".join(secrets.choice(GIVEN_NAME_KANJI) for _ in range(length))
    return f"{secrets.choice(FAMILY_NAMES)} {given_name}"


# {生成}ID生成
def generate_id(index):
    return f"pivd_{index:06d}"


# {生成}pass生成
def generate_password(_index):
    if secrets.randbelow(10) == 0:
        return secrets.choice(string.digits) * 6
    return "".join(secrets.choice(ALPHANUMERIC) for _ in range(16))


# {生成}年齢生成
def generate_age(_index):
    return secrets.randbelow(101)


# {生成}性別は名前や年齢とは独立に、男性と女性から等確率で選ぶ。
def generate_gender(_index):
    return secrets.choice(("男性", "女性"))


# {処理}指定できるカラム名と値を生成する関数を対応付ける。列指定を省略したときの順番は名前、id、pass
FIELD_GENERATORS = {
    "name": generate_name, "名前": generate_name,
    "id": generate_id, "user_id": generate_id,
    "pass": generate_password, "password": generate_password,
    "age": generate_age, "年齢": generate_age,
    "gender": generate_gender, "性別": generate_gender,
}
DEFAULT_FIELDS = ("name", "user_id", "password")




#python .\generate.py --count 100 --fields 名前 id pass --output result.csv

################################以下はファイル書き込みなどの処理#############################
# {書き込み}
def parse_fields(values):
    fields = []
    selected = set()
    for group in " ".join(values).split(","):
        names = group.split()
        if not names:
            raise ValueError("項目名が空です。")
        for name in names:
            if name not in FIELD_GENERATORS:
                raise ValueError(f"未対応の項目です: {name}。使用可能: {', '.join(FIELD_GENERATORS)}")
            # 「名前」と「name」のような別名も、生成関数が同じなら重複と判定する。
            generator = FIELD_GENERATORS[name]
            if generator in selected:
                raise ValueError(f"項目が重複しています: {name}")
            selected.add(generator)
            fields.append(name)
    return fields


# 【ファイル書き込み】指定された列名をCSVの先頭行に書き込む。
def write_records(stream, count, fields=DEFAULT_FIELDS):
    writer = csv.writer(stream)
    writer.writerow(fields)
    # 列順に生成関数を並べ、各行で必要な値だけを生成して1行ずつ書き込む。
    generators = [FIELD_GENERATORS[field] for field in fields]
    for index in range(1, count + 1):
        writer.writerow(generate(index) for generate in generators)


# 【ファイル書き込み】保存先に同名のファイルがあれば、書き込み前に処理を止める。
def save_csv(destination, count, fields=DEFAULT_FIELDS):
    if os.path.lexists(destination):
        raise FileExistsError(destination)

    temp_path = None
    try:
        # 途中で失敗しても指定先に未完成のCSVが残らないよう、同じフォルダーの一時ファイルを使う。
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="", dir=destination.parent,
            prefix=".pivd-", suffix=".tmp", delete=False,
        ) as stream:
            temp_path = Path(stream.name)
            write_records(stream, count, fields)
            # Pythonのバッファに残ったデータを書き出し、OSにディスクへの反映を要求する。
            stream.flush()
            os.fsync(stream.fileno())

        # Windowsでは名前変更、その他のOSではハードリンクで完成したCSVを指定先に置く。
        # 生成中に別のプロセスが同じ保存先を作成しても上書きしない。
        if os.name == "nt":
            os.rename(temp_path, destination)
            temp_path = None
        else:
            os.link(temp_path, destination)
    finally:
        # 書き込み失敗時やハードリンク作成後に残った一時ファイルを削除する。
        if temp_path is not None:
            temp_path.unlink()


# 【その他】コマンドラインから件数、保存先、出力列を受け取り、入力内容を確認する。
def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=parse_count, required=True,
                        metavar="1〜100,000", help=f"生成件数（{COUNT_RANGE}）")
    parser.add_argument("--output", required=True, type=Path, metavar="保存先",
                        help="新規作成する CSV ファイルのパス")
    parser.add_argument("--fields", nargs="+", default=DEFAULT_FIELDS, metavar="項目",
                        help="出力列をカンマまたは空白で順に指定。"
                             "名前/name、id/user_id、pass/password、年齢/age、性別/gender が使用可能。"
                             "省略時は name,user_id,password")
    args = parser.parse_args()
    try:
        fields = parse_fields(args.fields)
    except ValueError as error:
        parser.error(str(error))
    # 【その他】保存先を絶対パスに変換して保存処理を呼び出す。失敗時は理由を表示して1を返す。
    destination = args.output.absolute()
    try:
        save_csv(destination, args.count, fields)
    except FileExistsError:
        print(f"保存先がすでに存在します: {destination}", file=sys.stderr)
        return 1
    except OSError as error:
        print(f"CSV を保存できませんでした: {destination} ({error})", file=sys.stderr)
        return 1
    # 【その他】成功時は保存件数とファイルの場所を表示して0を返す。
    print(f"{args.count:,} 件を保存しました: {destination}")
    return 0


# 【その他】このファイルを直接実行したときにmainを呼び出し、戻り値を終了コードとして渡す。
if __name__ == "__main__":
    sys.exit(main())
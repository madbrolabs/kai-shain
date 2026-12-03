"""Claude 班と GPT 班が直す場所を、期限つきの札で管理する。"""

import argparse
from contextlib import contextmanager
from datetime import datetime
import errno
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time

if os.name == "nt":
    import msvcrt
else:
    import fcntl


TEAMS = ("claude", "gpt")
RESTRICTED = (
    "docs/shain/data.enc.json", "docs/CNAME", "docs/babel/", "kai_account/",
    "mon/", "atsume/", "uketsuke/", "hikkoshi/", "kyoudou/", "CLAUDE.md",
    "AGENTS.md", "README.md",
)
LEDGER_DIR = Path("C:/cl/kai_shain_kyoudou")
MAIN_REPO = Path("C:/cl/kai_shain")
GPT_ROOT = Path("C:/cl/kai_shain_gpt")
HOOK_SOURCE = Path(__file__).resolve().parent / "hooks"
DEFAULT_HOURS = 8
MAX_HOURS = 24
LOCK_WAIT = 10
STALE_LOCK = 30


class Refusal(Exception):
    pass


def guard_op(guard, acquire):
    if os.name == "nt":
        mode = msvcrt.LK_NBLCK if acquire else msvcrt.LK_UNLCK
        msvcrt.locking(guard.fileno(), mode, 1)
    else:
        mode = fcntl.LOCK_EX | fcntl.LOCK_NB if acquire else fcntl.LOCK_UN
        fcntl.flock(guard.fileno(), mode)


@contextmanager
def ledger_lock(directory):
    directory.mkdir(parents=True, exist_ok=True)
    lock = directory / "fuda.lock"
    deadline = time.monotonic() + LOCK_WAIT
    # 古いロックの確認から書き込み・解放までを、別の処理が横切らないようにする。
    # このファイル自体は残し、処理が落ちた時は OS がロックを解放する。
    with (directory / ".fuda.guard").open("a+b") as guard:
        while True:
            try:
                guard_op(guard, True)
            except OSError as error:
                if error.errno not in (errno.EACCES, errno.EAGAIN):
                    raise
            else:
                try:
                    if lock.exists() and time.time() - lock.stat().st_mtime > STALE_LOCK:
                        lock.unlink()
                    try:
                        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                    except FileExistsError:
                        pass
                    else:
                        os.close(fd)
                        try:
                            yield
                        finally:
                            lock.unlink()
                        return
                finally:
                    guard_op(guard, False)
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise Refusal("札の台帳を10秒待ちましたが、開けませんでした。")
            time.sleep(min(0.05, remaining))


def atomic_write(path, data, mode=None):
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=f".{path.name}.",
                                     delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(data)
            stream.close()
            if mode is not None:
                temporary.chmod(mode)
            os.replace(temporary, path)
        finally:
            stream.close()
            temporary.unlink(missing_ok=True)


def normalize(path):
    value = path.replace("\\", "/")
    parts = [part for part in value.split("/") if part not in ("", ".")]
    if (value.startswith("/") or not parts
            or any(part.endswith((".", " ")) or re.search(r'[:*?"<>|\x00-\x1f]', part)
                   for part in parts)):
        raise Refusal(f"倉庫の中の道を指定してください（{path!r}）。")
    return "/".join(parts) + ("/" if value.endswith("/") else "")


def covers(place, path):
    place, path = place.casefold(), path.casefold()
    return place == path or (place.endswith("/") and path.startswith(place))


def overlaps(first, second):
    return (first.rstrip("/").casefold() == second.rstrip("/").casefold()
            or covers(first, second) or covers(second, first))


def gpt_allowed(path):
    return covers("docs/", path) and not any(overlaps(path, item) for item in RESTRICTED)


def check_team(team):
    if team not in TEAMS:
        raise Refusal(f"班は claude か gpt を指定してください（{team!r}）。")


def conflict(tickets, team, path):
    for ticket in tickets:
        if ticket["team"] == team:
            continue
        for place in ticket["paths"]:
            if overlaps(place, path):
                return f"{path} は {ticket['team']} 班の {ticket['job']}（{ticket['id']}・{place}）と重なります。"
    return None


def git(*args, cwd=None):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, check=True)


def staged_paths():
    result = git("diff", "--cached", "--name-only", "--no-renames", "-z")
    return [path for path in result.stdout.decode("utf-8").split("\0") if path]


def run_ticket_command(args):
    directory = Path(os.environ.get("KAI_KYOUDOU") or LEDGER_DIR)
    ledger = directory / "fuda.json"
    with ledger_lock(directory):
        before = ledger.read_bytes() if ledger.exists() else None
        state = json.loads(before) if before is not None else {"serial": 0, "tickets": []}
        now = time.time()
        timestamp = datetime.fromtimestamp(now).astimezone()
        history = []

        def record(action, **details):
            history.append({"time": timestamp.isoformat(timespec="seconds"),
                            "action": action, **details})

        active = []
        for ticket in state["tickets"]:
            if ticket["expires"] <= now:
                record("期限切れ", ticket=ticket)
            else:
                active.append(ticket)
        state["tickets"] = active

        try:
            message = apply_ticket_command(args, state, now, timestamp, record)
            result = 0
        except Refusal as error:
            message = str(error)
            record("断った", command=args.command, reason=message,
                   team=getattr(args, "team", None),
                   target=getattr(args, "target", None), job=getattr(args, "job", None))
            result = 1

        if before is None or json.loads(before) != state:
            data = json.dumps(state, ensure_ascii=False, indent=2) + "\n"
            atomic_write(ledger, data.encode("utf-8"))
        if history:
            with (directory / "rireki.jsonl").open("a", encoding="utf-8", newline="\n") as stream:
                for event in history:
                    stream.write(json.dumps(event, ensure_ascii=False) + "\n")
    print(message)
    return result


def apply_ticket_command(args, state, now, timestamp, record):
    active = state["tickets"]
    if args.command == "toru":
        check_team(args.team)
        paths = list(dict.fromkeys(normalize(path) for path in args.paths))
        for path in paths:
            if args.team == "gpt" and not gpt_allowed(path):
                raise Refusal(f"{path} は GPT 班が札を取れる場所の外です。")
            collision = conflict(active, args.team, path)
            if collision:
                raise Refusal(collision)
        state["serial"] += 1
        number = f"F{timestamp:%m%d-%H%M%S}-{state['serial']}"
        ticket = {"id": number, "team": args.team, "job": args.job,
                  "paths": paths, "expires": now + args.jikan * 3600}
        active.append(ticket)
        record("取った", ticket=ticket)
        return f"札を取りました {number}"

    if args.command == "kakunin":
        check_team(args.team)
        paths = staged_paths() if args.staged else args.paths
        problems = []
        for path in paths:
            path = normalize(path)
            if args.team == "gpt" and not gpt_allowed(path):
                problems.append(f"{path} は GPT 班が作業できる場所の外です。")
            elif not any(covers(place, path) for ticket in active if ticket["team"] == args.team
                         for place in ticket["paths"]):
                problems.append(f"{path} は {args.team} 班の札の外です。")
            collision = conflict(active, args.team, path)
            if collision:
                problems.append(collision)
        if problems:
            raise Refusal("\n".join(problems))
        return "札を確かめました。"

    if args.command == "miru":
        lines = []
        for ticket in active:
            minutes = math.ceil((ticket["expires"] - now) / 60)
            lines.append(f"{ticket['id']} {ticket['team']} {ticket['job']} "
                         f"{', '.join(ticket['paths'])} 残り{minutes // 60}時間{minutes % 60}分")
        return "\n".join(lines) or "生きている札はありません。"

    if args.command == "kaesu" and args.zenbu:
        check_team(args.target)
        returned = [ticket for ticket in active if ticket["team"] == args.target]
        state["tickets"] = [ticket for ticket in active if ticket["team"] != args.target]
        for ticket in returned:
            record("返した", ticket=ticket)
        return f"{args.target} 班の札を {len(returned)} 枚返しました。"

    ticket = next((item for item in active if item["id"] == args.target), None)
    if ticket is None:
        raise Refusal(f"生きている札に {args.target} は見つかりません。")
    if args.command == "nobasu":
        ticket["expires"] = min(ticket["expires"] + args.jikan * 3600, now + MAX_HOURS * 3600)
        record("伸ばした", ticket=ticket)
        return f"札を延ばしました {args.target}"
    active.remove(ticket)
    record("返した", ticket=ticket)
    return f"札を返しました {args.target}"


def git_matches(*args):
    try:
        git(*args, cwd=MAIN_REPO)
    except subprocess.CalledProcessError as error:
        if error.returncode == 1:
            return False
        raise
    return True


def worktree_command(args):
    if not re.fullmatch(r"[a-z0-9-]{2,30}", args.job):
        raise Refusal("仕事名は英小文字・数字・ハイフンで2〜30字にしてください。")
    branch = f"kari/gpt-{args.job}"
    branch_ref = f"refs/heads/{branch}"
    target = GPT_ROOT / args.job
    exists = target.exists() or target.is_symlink()
    has_branch = git_matches("show-ref", "--verify", "--quiet", branch_ref)
    if args.command == "ba":
        if exists or has_branch:
            raise Refusal(f"作業場か枝がすでにあります（{target}・{branch}）。")
        git("fetch", "-q", "origin", cwd=MAIN_REPO)
        git("worktree", "add", "-b", branch, str(target), "origin/main", cwd=MAIN_REPO)
        return f"作業場を作りました {target}（{branch}）"

    if not has_branch:
        raise Refusal(f"枝が見つかりません（{branch}）。")
    if exists:
        info = git("rev-parse", "--path-format=absolute", "--show-toplevel", "--git-common-dir",
                   cwd=target).stdout.decode("utf-8").splitlines()
        common = git("rev-parse", "--path-format=absolute", "--git-common-dir",
                     cwd=MAIN_REPO).stdout.decode("utf-8").strip()
        if Path(info[0]) != target.resolve() or Path(info[1]) != Path(common):
            raise Refusal(f"指定の作業場を確かめられません（{target}）。")
        head = git("symbolic-ref", "-q", "HEAD", cwd=target).stdout.decode("utf-8").strip()
        if head != branch_ref:
            raise Refusal(f"作業場が別の枝を開いています（{target}）。")
        if git("status", "--porcelain", "--untracked-files=all", cwd=target).stdout:
            raise Refusal(f"作業場に未コミットの物があります（{target}）。")

    main_refs = ((".", "refs/heads/main"), ("origin", "refs/remotes/origin/main"))
    merged_remote = next((remote for remote, ref in main_refs
                          if git_matches("show-ref", "--verify", "--quiet", ref)
                          and git_matches("merge-base", "--is-ancestor", branch_ref, ref)), None)
    if exists:
        git("worktree", "remove", str(target), cwd=MAIN_REPO)
    if merged_remote is None:
        reason = f"main への取り込みを確認できないため、枝を残しました（{branch}）。"
        raise Refusal(f"作業場を外しました。{reason}" if exists else reason)
    # branch -d にも取り込みを確認した側の main を使わせる。設定は保存しない。
    git("-c", f"branch.{branch}.remote={merged_remote}",
        "-c", f"branch.{branch}.merge=refs/heads/main",
        "branch", "-d", "--", branch, cwd=MAIN_REPO)
    return f"片付けました {target}（{branch}）"


def install_hooks():
    common = git("rev-parse", "--path-format=absolute", "--git-common-dir",
                 cwd=MAIN_REPO).stdout.decode("utf-8").strip()
    hooks = Path(common) / "hooks"
    sources = {name: (HOOK_SOURCE / name).read_bytes().replace(b"\r\n", b"\n")
               for name in ("pre-commit", "pre-push")}
    hooks.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    for name, data in sources.items():
        destination = hooks / name
        if destination.exists() or destination.is_symlink():
            shutil.copy2(destination, hooks / f"{name}.bak_{timestamp}", follow_symlinks=False)
        atomic_write(destination, data, mode=0o755)
    return f"フックを置きました {hooks}"


class JapaneseParser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, "使い方が違います。--help で命令を確認してください。\n")


def hours(text):
    value = float(text)
    if not 0 < value <= MAX_HOURS:
        raise argparse.ArgumentTypeError("時間は0より大きく24以下で指定してください。")
    return value


def parse_args(argv):
    parser = JapaneseParser(description="札を取る・返す・確かめる。",
                            usage="mochiba.py 命令 [引数]（各命令の説明は 命令 --help）")
    commands = parser.add_subparsers(dest="command", required=True, metavar="命令")
    take = commands.add_parser("toru", help="札を取る")
    take.add_argument("team", metavar="班")
    take.add_argument("job", metavar="仕事名")
    take.add_argument("paths", metavar="場所", nargs="+")
    extend = commands.add_parser("nobasu", help="札を延ばす")
    extend.add_argument("target", metavar="札番号")
    for command in (take, extend):
        command.add_argument("--jikan", metavar="時間", type=hours, default=DEFAULT_HOURS,
                             help="時間を指定する（既定8、最大24）")
    give_back = commands.add_parser("kaesu", help="札を返す")
    give_back.add_argument("target", metavar="札番号または班")
    give_back.add_argument("--zenbu", action="store_true", help="指定の班の札をすべて返す")
    commands.add_parser("miru", help="生きている札を表示する")
    check = commands.add_parser("kakunin", help="札で作業できる道か確認する")
    check.add_argument("team", metavar="班")
    check.add_argument("paths", metavar="道", nargs="*")
    check.add_argument("--staged", action="store_true", help="コミットに入る道を確認する")
    for name, help_text in (("ba", "GPT 班の作業場を作る"), ("katazuke", "作業場を片付ける")):
        commands.add_parser(name, help=help_text).add_argument("job", metavar="仕事名")
    commands.add_parser("secchi", help="共通のフック置き場へフックを置く")
    args = parser.parse_args(argv)
    if args.command == "kakunin" and bool(args.paths) == args.staged:
        check.error("道か --staged の片方を指定してください。")
    return args


def main(argv=None):
    args = parse_args(argv)
    try:
        if args.command == "secchi":
            print(install_hooks())
        elif args.command in ("ba", "katazuke"):
            print(worktree_command(args))
        else:
            return run_ticket_command(args)
    except Refusal as error:
        print(error)
        return 1
    except subprocess.CalledProcessError as error:
        detail = error.stderr.decode("utf-8", errors="replace").strip()
        print(f"Git の操作ができませんでした。\n{detail}".strip())
        return 1
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"処理を終えられませんでした（{error}）。")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

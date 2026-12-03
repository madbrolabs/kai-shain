import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch


KYOUDOU = Path(__file__).resolve().parents[1]
SCRIPT = KYOUDOU / "mochiba.py"
SPEC = importlib.util.spec_from_file_location("mochiba", SCRIPT)
mochiba = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(mochiba)


class MochibaTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="mochiba-", dir=KYOUDOU)
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.ledger = self.root / "札"
        self.env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
        self.env.update(KAI_KYOUDOU=str(self.ledger), GIT_CONFIG_NOSYSTEM="1",
                        GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT="0")

    def run_command(self, command, cwd, expected=0):
        result = subprocess.run(command, cwd=cwd, env=self.env, encoding="utf-8",
                                errors="replace", capture_output=True, timeout=25)
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, expected, output)
        return output.strip()

    def cli(self, *args, cwd=None, expected=0):
        return self.run_command([sys.executable, "-I", "-X", "utf8", str(SCRIPT), *args],
                                cwd or self.root, expected)

    def git(self, repo, *args, expected=0):
        return self.run_command(["git", *args], repo, expected)

    def take(self, team, *paths, job="試しの仕事", expected=0):
        return self.cli("toru", team, job, *paths, expected=expected).split()[-1]

    def state(self):
        return self.read_json(self.ledger / "fuda.json")

    @staticmethod
    def read_json(path):
        return json.loads(path.read_text(encoding="utf-8"))

    def actions(self):
        return [json.loads(line)["action"] for line in
                (self.ledger / "rireki.jsonl").read_text(encoding="utf-8").splitlines()]

    def make_repo(self, name="repo"):
        repo = self.root / name
        repo.mkdir()
        self.git(repo, "init", "--initial-branch=main")
        self.git(repo, "config", "user.name", "試験")
        self.git(repo, "config", "user.email", "test@example.invalid")
        self.git(repo, "config", "core.autocrlf", "false")
        (repo / "kyoudou").mkdir()
        shutil.copyfile(SCRIPT, repo / "kyoudou" / "mochiba.py")
        self.git(repo, "add", "--", "kyoudou/mochiba.py")
        self.git(repo, "commit", "-m", "土台")
        return repo

    def install(self, repo):
        self.local_cli(repo, "secchi")

    def local_cli(self, repo, *args, expected=0):
        stdout = io.StringIO()
        with (patch.object(mochiba, "MAIN_REPO", repo),
              patch.object(mochiba, "GPT_ROOT", self.root / "GPT 作業場"),
              patch.dict(os.environ, self.env, clear=True), contextlib.redirect_stdout(stdout)):
            code = mochiba.main(args)
        output = stdout.getvalue().strip()
        self.assertEqual(code, expected, output)
        return output

    def edit_file(self, repo, path):
        destination = repo / path
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text("本文\n", encoding="utf-8")
        self.git(repo, "add", "--", path)

    def test_take_same_path_and_same_team(self):
        number = self.take("gpt", "docs/en/index.html")
        self.assertRegex(number, r"^F\d{4}-\d{6}-\d+$")
        collision = self.cli("toru", "claude", "別の仕事", "DOCS/en/index.html", expected=1)
        self.assertIn(f"gpt 班の 試しの仕事（{number}", collision)
        self.assertNotEqual(number, self.take("gpt", "docs/en/index.html"))
        listing = self.cli("miru")
        self.assertIn(f"{number} gpt 試しの仕事 docs/en/index.html 残り", listing)
        self.assertEqual(self.actions(), ["取った", "断った", "取った"])

    def test_folder_conflicts_both_ways_without_prefix_false_match(self):
        self.take("gpt", "docs\\hivot\\")
        self.take("claude", "docs/hivot/index.html", expected=1)
        self.take("claude", "docs/hivot/sub/", expected=1)
        self.take("claude", "docs/hivot-other/index.html")
        self.take("claude", "docs/elsewhere/index.html")
        self.take("gpt", "docs/elsewhere/", expected=1)

    def test_expiry_is_removed_and_does_not_block(self):
        number = self.take("gpt", "docs/en/")
        path = self.ledger / "fuda.json"
        state = self.state()
        state["tickets"][0]["expires"] = time.time() - 5
        path.write_text(json.dumps(state), encoding="utf-8")
        self.assertNotIn(number, self.cli("miru"))
        self.take("claude", "docs/en/")
        self.assertEqual(self.actions(), ["取った", "期限切れ", "取った"])

    def test_extend_and_return_one_or_all(self):
        first = self.take("gpt", "docs/en/")
        expires = self.state()["tickets"][0]["expires"]
        self.cli("nobasu", first, "--jikan", "1.5")
        self.assertEqual(self.state()["tickets"][0]["expires"], expires + 5400)
        self.cli("nobasu", first, "--jikan", "24")
        self.assertLessEqual(self.state()["tickets"][0]["expires"], time.time() + 24 * 3600)
        self.cli("kaesu", first)
        self.cli("kaesu", first, expected=1)
        self.take("gpt", "docs/en/", "docs/hivot/")
        self.take("gpt", "docs/more/")
        keep = self.take("claude", "docs/ja/")
        self.cli("kaesu", "gpt", "--zenbu")
        self.assertEqual([ticket["id"] for ticket in self.state()["tickets"]], [keep])
        self.assertEqual(self.actions().count("返した"), 3)

    def test_protected_paths_and_outside_docs(self):
        protected = (*mochiba.RESTRICTED, "docs/babel/index.html", "docs/shain/", "docs/", "root.txt")
        self.take("claude", *protected)
        for path in protected:
            with self.subTest(path=path):
                refusal = self.cli("toru", "gpt", "試し", path, expected=1)
                self.assertIn("札を取れる場所の外", refusal)
        self.assertIn("作業できる場所の外", self.cli("kakunin", "gpt", "DOCS/cname", expected=1))

    def test_refuse_unsafe_paths_and_invalid_input(self):
        for path in ("../docs/en/index.html", "docs/en/../CNAME", "/docs/en/index.html",
                     r"C:\docs\en\index.html", "C:docs/en/index.html", "//server/share",
                     "docs/CNAME.", "docs/a.html:stream"):
            with self.subTest(path=path):
                self.assertIn("倉庫の中の道", self.cli("toru", "gpt", "試し", path, expected=1))
        self.cli("toru", "other", "試し", "docs/en/", expected=1)
        self.cli("toru", "gpt", "試し", "docs/en/", "--jikan", "25", expected=2)
        self.cli("kakunin", "gpt", expected=2)
        self.assertEqual(self.state()["tickets"], [])

    def test_check_paths_and_conflict(self):
        self.take("gpt", "docs/en/")
        self.take("claude", "docs/ja/", job="日本語ページ")
        self.cli("kakunin", "gpt", "docs/en/index.html", "docs/en/sub/file.html")
        refusal = self.cli("kakunin", "gpt", "docs/outside.html", "docs/ja/index.html", expected=1)
        self.assertIn("docs/outside.html は gpt 班の札の外", refusal)
        self.assertIn("claude 班の 日本語ページ", refusal)

    def test_two_takes_at_once_with_stale_lock(self):
        self.ledger.mkdir()
        lock = self.ledger / "fuda.lock"
        lock.touch()
        old = time.time() - 31
        os.utime(lock, (old, old))
        command = [sys.executable, "-I", "-X", "utf8", str(SCRIPT), "toru"]
        with contextlib.ExitStack() as stack:
            processes = []
            for team in ("gpt", "claude"):
                process = stack.enter_context(subprocess.Popen(
                    [*command, team, "同時の仕事", "docs/en/"], cwd=self.root, env=self.env,
                    encoding="utf-8", stdout=subprocess.PIPE, stderr=subprocess.PIPE))
                processes.append(process)
            for process in processes:
                try:
                    process.communicate(timeout=15)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.communicate()
                    raise
        self.assertEqual(sorted(process.returncode for process in processes), [0, 1])
        self.assertEqual(len(self.state()["tickets"]), 1)
        self.assertEqual(self.actions(), ["取った", "断った"])
        self.assertFalse(lock.exists())

    def test_live_lock_is_not_removed(self):
        self.ledger.mkdir()
        lock = self.ledger / "fuda.lock"
        lock.write_text("別の処理", encoding="utf-8")
        with patch.object(mochiba, "LOCK_WAIT", 0.1):
            with self.assertRaises(mochiba.Refusal):
                with mochiba.ledger_lock(self.ledger):
                    self.fail("新しいロックを横取りしました")
        self.assertEqual(lock.read_text(encoding="utf-8"), "別の処理")

    def test_staged_check_includes_both_sides_of_rename(self):
        repo = self.make_repo()
        self.edit_file(repo, "docs/元の名前.html")
        self.git(repo, "commit", "-m", "元のファイル")
        self.git(repo, "mv", "docs/元の名前.html", "docs/新しい 名.html")
        self.take("gpt", "docs/新しい 名.html")
        self.assertIn("docs/元の名前.html", self.cli("kakunin", "gpt", "--staged", cwd=repo, expected=1))
        self.take("gpt", "docs/元の名前.html")
        self.cli("kakunin", "gpt", "--staged", cwd=repo)

    def test_pre_commit_blocks_outside_ticket_in_linked_worktree(self):
        main = self.make_repo()
        self.install(main)
        repo = self.root / "別の 作業場"
        self.git(main, "worktree", "add", "-b", "kari/gpt-test", str(repo))
        self.edit_file(repo, "docs/en/日本語 ページ.html")
        error = self.git(repo, "commit", "-m", "止まる", expected=1)
        self.assertIn("gpt 班の札の外", error)
        self.take("gpt", "docs/en/")
        self.git(repo, "commit", "-m", "通る")
        self.edit_file(main, "docs/CNAME")
        self.git(main, "commit", "-m", "main は札なしで通る")
        self.git(main, "worktree", "remove", str(repo))

    def test_pre_push_blocks_main_from_gpt_branch(self):
        repo = self.make_repo()
        self.install(repo)
        remote = self.root / "remote.git"
        self.git(self.root, "init", "--bare", "--initial-branch=main", str(remote))
        self.git(repo, "switch", "-c", "kari/gpt-test")
        result = self.git(repo, "push", str(remote), "HEAD:refs/heads/main", expected=1)
        self.assertIn("main へは送れません", result)
        self.git(remote, "show-ref", "--verify", "--quiet", "refs/heads/main", expected=1)
        self.git(repo, "push", str(remote), "HEAD:refs/heads/kari/gpt-test")
        self.git(repo, "switch", "main")
        self.git(repo, "push", str(remote), "HEAD:refs/heads/main")

    def test_install_hooks_backs_up_previous_files(self):
        repo = self.make_repo()
        hooks = repo / ".git" / "hooks"
        for name in ("pre-commit", "pre-push"):
            (hooks / name).write_bytes(b"old hook\n")
        self.install(repo)
        for name in ("pre-commit", "pre-push"):
            self.assertTrue((hooks / name).read_bytes().startswith(b"#!/bin/sh\n"))
            backups = list(hooks.glob(f"{name}.bak_*"))
            self.assertEqual([path.read_bytes() for path in backups], [b"old hook\n"])

    def test_create_and_clean_worktree_with_local_origin(self):
        repo = self.make_repo()
        remote = self.root / "remote.git"
        self.git(self.root, "clone", "--bare", str(repo), str(remote))
        self.git(repo, "remote", "add", "origin", str(remote))
        self.local_cli(repo, "ba", "../private", expected=1)
        self.local_cli(repo, "ba", "test-1")
        worktree = self.root / "GPT 作業場" / "test-1"
        branch = "kari/gpt-test-1"
        self.assertEqual(self.git(worktree, "branch", "--show-current"), branch)
        self.assertEqual(self.git(worktree, "rev-parse", "HEAD"), self.git(repo, "rev-parse", "origin/main"))
        self.local_cli(repo, "ba", "test-1", expected=1)
        self.edit_file(worktree, "docs/work.html")
        refusal = self.local_cli(repo, "katazuke", "test-1", expected=1)
        self.assertIn("未コミット", refusal)
        self.assertTrue((worktree / "docs/work.html").is_file())
        self.git(worktree, "commit", "-m", "取り込み前")
        refusal = self.local_cli(repo, "katazuke", "test-1", expected=1)
        self.assertIn("枝を残しました", refusal)
        self.assertFalse(worktree.exists())
        self.git(repo, "show-ref", "--verify", "--quiet", f"refs/heads/{branch}")
        self.git(repo, "merge", "--ff-only", branch)
        self.local_cli(repo, "katazuke", "test-1")
        self.git(repo, "show-ref", "--verify", "--quiet", f"refs/heads/{branch}", expected=1)


if __name__ == "__main__":
    unittest.main()

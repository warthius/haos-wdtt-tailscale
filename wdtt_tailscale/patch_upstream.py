"""Fail-closed patches for the pinned upstream wdttd source."""
from __future__ import annotations

import pathlib
import re
import sys


def patch(path: pathlib.Path) -> None:
    src = path.read_text(encoding="utf-8")
    matcher = re.compile(
        r"(\tvar routes \[\]string\n)"
        r"(\tgw, uplinkDev := gatewayForUplink\(uplinkIface\)\n.*?)"
        r"(?=\t// full —|\tif mode == ModeFull \{)",
        re.DOTALL,
    )

    def fix(match: re.Match[str]) -> str:
        statements = match.group(2)
        return (
            match.group(1)
            + "\tif mode != ModeExternal {\n"
            + "".join("\t" + line for line in statements.splitlines(keepends=True))
            + "\t}\n"
        )

    changed, count = matcher.subn(fix, src)
    if count != 2:
        raise SystemExit(
            f"FAIL CLOSED: expected exactly 2 upstream bypass route sections, found {count}"
        )
    if changed.count("if mode != ModeExternal {") != 2:
        raise SystemExit("FAIL CLOSED: unguarded routing code")

    path.write_text(changed, encoding="utf-8")


TURN_AUTH_TEST = '''
func TestIsTURNAllocateUnauthorized(t *testing.T) {
    tests := []struct {
        name string
        err  string
        want bool
    }{
        {
            name: "actual TURN Allocate 401",
            err:  "TURN Allocate: Allocate error response (error 401: Unauthorized)",
            want: true,
        },
        {
            name: "TURN Allocate 401 Unauthorized",
            err:  "TURN Allocate: 401 Unauthorized",
            want: true,
        },
        {
            name: "VK API 401 is not TURN error",
            err:  "VK API error: error 401: Unauthorized",
            want: false,
        },
        {
            name: "TURN Listen 401 is not Allocate error",
            err:  "TURN Listen: error 401: Unauthorized",
            want: false,
        },
        {
            name: "TURN Allocate 403 is not 401",
            err:  "TURN Allocate: error 403: Forbidden",
            want: false,
        },
        {
            name: "unauthorized without status code",
            err:  "TURN Allocate: Unauthorized",
            want: false,
        },
    }

    for _, tt := range tests {
        t.Run(tt.name, func(t *testing.T) {
            if got := isTURNAllocateUnauthorized(tt.err); got != tt.want {
                t.Errorf("isTURNAllocateUnauthorized(%q) = %v, want %v",
                    tt.err, got, tt.want)
            }
        })
    }
}
'''


def patch_turn_auth(group_path: pathlib.Path, test_path: pathlib.Path) -> None:
    group_src = group_path.read_text(encoding="utf-8")
    test_src = test_path.read_text(encoding="utf-8")

    if "func isTURNAllocateUnauthorized(" in group_src:
        raise SystemExit("FAIL CLOSED: TURN auth helper already exists")
    if "func TestIsTURNAllocateUnauthorized(" in test_src:
        raise SystemExit("FAIL CLOSED: TURN auth test already exists")
    if group_src.count("func WorkerGroup(") != 1:
        raise SystemExit("FAIL CLOSED: expected exactly one WorkerGroup declaration")
    if '"strings"' not in group_src:
        raise SystemExit('FAIL CLOSED: upstream group.go no longer imports "strings"')
    if not test_src.startswith("package core\n") or '"testing"' not in test_src:
        raise SystemExit("FAIL CLOSED: unexpected upstream group_test.go structure")

    matcher = re.compile(
        r'(?m)^(\t+)turnAllocAttrMissing := strings\.Contains\(errStrLower, "turn allocate"\) &&\n'
        r'\1\tstrings\.Contains\(errStrLower, "attribute not found"\)\n'
        r'\1turnCredRefreshNeeded := turnAllocAttrMissing \|\|\n'
    )
    matches = list(matcher.finditer(group_src))
    if len(matches) != 1:
        raise SystemExit(
            f"FAIL CLOSED: expected exactly one TURN refresh condition, found {len(matches)}"
        )

    indent = matches[0].group(1)
    replacement = (
        f'{indent}turnAllocAttrMissing := strings.Contains(errStrLower, "turn allocate") &&\n'
        f'{indent}\tstrings.Contains(errStrLower, "attribute not found")\n'
        f'{indent}turnAllocUnauthorized := isTURNAllocateUnauthorized(errStr)\n'
        f'{indent}turnCredRefreshNeeded := turnAllocAttrMissing ||\n'
        f'{indent}\tturnAllocUnauthorized ||\n'
    )
    changed_group = (
        group_src[:matches[0].start()]
        + replacement
        + group_src[matches[0].end():]
    )

    helper = '''
// isTURNAllocateUnauthorized identifies a 401 response from TURN Allocate.
// Other 401 errors, including VK API errors, must not trigger TURN refresh.
func isTURNAllocateUnauthorized(errStr string) bool {
    lower := strings.ToLower(errStr)
    return strings.Contains(lower, "turn allocate") &&
        (strings.Contains(lower, "error 401") ||
            strings.Contains(lower, "401 unauthorized"))
}

'''
    changed_group = changed_group.replace(
        "func WorkerGroup(",
        helper + "func WorkerGroup(",
        1,
    )

    changed_tests = test_src.rstrip() + "\n\n" + TURN_AUTH_TEST.strip() + "\n"

    if changed_group.count("turnAllocUnauthorized := isTURNAllocateUnauthorized(errStr)") != 1:
        raise SystemExit("FAIL CLOSED: TURN auth refresh condition was not inserted exactly once")

    # Write only after all structural checks have succeeded.
    group_path.write_text(changed_group, encoding="utf-8")
    test_path.write_text(changed_tests, encoding="utf-8")




def patch_vk_teams(core_dir: pathlib.Path) -> None:
    """Add the VK Teams credential provider without changing the pinned server protocol."""
    core_path = core_dir / "core.go"
    creds_path = core_dir / "creds.go"
    group_path = core_dir / "group.go"
    session_path = core_dir / "session.go"

    core_src = core_path.read_text(encoding="utf-8")
    old_mode = '''\tcase "legacy":
\t\treturn "legacy"
\tdefault:
'''
    new_mode = '''\tcase "legacy":
\t\treturn "legacy"
\tcase "teams":
\t\treturn "teams"
\tdefault:
'''
    if core_src.count(old_mode) != 1:
        raise SystemExit("FAIL CLOSED: unexpected VK auth mode normalizer")
    core_path.write_text(core_src.replace(old_mode, new_mode), encoding="utf-8")

    creds_src = creds_path.read_text(encoding="utf-8")
    old_fetch = '''func fetchVkCreds(ctx context.Context, link string, streamID int, captchaResultChan chan string, getCaptchaMode func() string, getVKAuthMode func() string, emitCaptchaRequest func(mode, redirectURI, sessionToken string)) (string, string, []string, error) {
\tif time.Now().Unix() < globalCaptchaLockout.Load() {
'''
    new_fetch = '''func fetchVkCreds(ctx context.Context, link string, streamID int, captchaResultChan chan string, getCaptchaMode func() string, getVKAuthMode func() string, emitCaptchaRequest func(mode, redirectURI, sessionToken string)) (string, string, []string, error) {
\tif getVKAuthMode != nil && getVKAuthMode() == "teams" {
\t\tcreds, err := fetchTeamsCredentials(ctx, link, streamID)
\t\tif err != nil {
\t\t\treturn "", "", nil, err
\t\t}
\t\treturn creds.Username, creds.Password, cloneStringSlice(creds.ServerAddrs), nil
\t}
\tif time.Now().Unix() < globalCaptchaLockout.Load() {
'''
    if creds_src.count(old_fetch) != 1:
        raise SystemExit("FAIL CLOSED: unexpected fetchVkCreds entry point")
    creds_path.write_text(creds_src.replace(old_fetch, new_fetch), encoding="utf-8")

    group_src = group_path.read_text(encoding="utf-8")
    old_refresh = '''\trefreshCreds := func(reason string) bool {
\t\trefreshMu.Lock()
\t\tdefer refreshMu.Unlock()

\t\tnow := time.Now().Unix()
'''
    new_refresh = '''\trefreshCreds := func(reason string) bool {
\t\trefreshMu.Lock()
\t\tdefer refreshMu.Unlock()

\t\tnow := time.Now().Unix()
'''
    if group_src.count(old_refresh) != 1:
        raise SystemExit("FAIL CLOSED: unexpected TURN refresh function")
    group_src = group_src.replace(old_refresh, new_refresh)
    throttle_anchor = '''\t\tif last > 0 && now-last < 15 {
\t\t\tlog.Printf("[TURN] Креды уже обновлялись %d сек назад, ждём следующий retry (%s)", now-last, reason)
\t\t\treturn true
\t\t}

\t\tgetStreamCache(credStreamID).invalidate(credStreamID)'''
    throttle_replacement = '''\t\tif last > 0 && now-last < 15 {
\t\t\tlog.Printf("[TURN] Креды уже обновлялись %d сек назад, ждём следующий retry (%s)", now-last, reason)
\t\t\treturn true
\t\t}

\t\tif getVKAuthMode != nil && getVKAuthMode() == "teams" {
\t\t\tdropTeamsStored(getCacheID(credStreamID))
\t\t}
\t\tgetStreamCache(credStreamID).invalidate(credStreamID)'''
    if group_src.count(throttle_anchor) != 1:
        raise SystemExit("FAIL CLOSED: unexpected TURN refresh throttle block")
    group_src = group_src.replace(throttle_anchor, throttle_replacement)
    ready_match = re.compile(r'(?m)^(\t+if sessErr == nil \{\n)(\t+continue\n)(\t+\})')
    ready_matches = list(ready_match.finditer(group_src))
    if len(ready_matches) != 1:
        raise SystemExit(f"FAIL CLOSED: expected one successful-session branch, found {len(ready_matches)}")
    m = ready_matches[0]
    indent = m.group(1).split("if sessErr")[0]
    ready = (
        m.group(1)
        + indent + "\tif getVKAuthMode != nil && getVKAuthMode() == \"teams\" {\n"
        + indent + "\t\tconfirmTeamsStored(getCacheID(credStreamID))\n"
        + indent + "\t}\n"
        + m.group(2) + m.group(3)
    )
    group_src = group_src[:m.start()] + ready + group_src[m.end():]
    group_path.write_text(group_src, encoding="utf-8")

    session_src = session_path.read_text(encoding="utf-8")
    ready_line = '''\tlog.Printf("[ВОРКЕР #%d] [READY] Туннель готов к работе ✓", sessionID)
'''
    if session_src.count(ready_line) != 1:
        raise SystemExit("FAIL CLOSED: unexpected RunSession READY marker")
    session_src = session_src.replace(
        ready_line,
        ready_line + "\tconfirmTeamsStored(getCacheID(creds.CacheStreamID))\n",
    )
    session_path.write_text(session_src, encoding="utf-8")


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit(
            "Usage: patch_upstream.py <openwrt.go> <group.go> <group_test.go>"
        )

    patch(pathlib.Path(sys.argv[1]))
    patch_turn_auth(pathlib.Path(sys.argv[2]), pathlib.Path(sys.argv[3]))
    patch_vk_teams(pathlib.Path(sys.argv[3]).parent)

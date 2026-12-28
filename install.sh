#!/bin/sh
# Installs Chess Line Interface, Python if needed, and Stockfish on macOS and Linux:
#   curl -LsSf https://raw.githubusercontent.com/Sujay2004-real/chess-line-interface/HEAD/install.sh | sh
# Run it again to update. Everything goes in your own user folders; no administrator access.
# CHESS_LINE_PACKAGE installs something other than the latest PyPI release, such as a wheel.

set -eu

UV_VERSION=0.14.0

say() { printf '%s\n' "$*"; }
fail() {
    printf '\nInstallation stopped: %s\n' "$*" >&2
    exit 1
}

sha256() {
    if command -v sha256sum >/dev/null 2>&1; then
        sha256sum "$1" | cut -d ' ' -f 1
    else
        shasum -a 256 "$1" | cut -d ' ' -f 1
    fi
}

download() {
    if command -v curl >/dev/null 2>&1; then
        curl -LsSf --retry 3 -o "$2" "$1"
    elif command -v wget >/dev/null 2>&1; then
        wget -q -O "$2" "$1"
    else
        fail "curl or wget is needed. Install one of them, then try again."
    fi
}

main() {
    [ -n "${HOME:-}" ] || fail "HOME is not set."
    data="${XDG_DATA_HOME:-$HOME/.local/share}/chess-line-interface"
    system=$(uname -s)
    machine=$(uname -m)
    if [ "$system" = Darwin ]; then
        data="$HOME/Library/Application Support/chess-line-interface"
        # A terminal running under Rosetta reports an Intel processor on Apple silicon.
        if [ "$(sysctl -n hw.optional.arm64 2>/dev/null || true)" = 1 ]; then machine=arm64; fi
    fi

    # uv (https://github.com/astral-sh/uv) fetches Python and the app. The download is
    # checked against these SHA-256 values, used once, and removed.
    case "$system-$machine" in
        Darwin-arm64)
            target=aarch64-apple-darwin
            digest=9f29a3f22aff771cb5695eb5e3f77e359177e6d09ea0278b0aa3928ec6b63fb1 ;;
        Darwin-x86_64)
            target=x86_64-apple-darwin
            digest=07fdb9ee2c47f75a690aa112499a47795d16f4d4c6003e1fb039d129a7f75f45 ;;
        Linux-x86_64 | Linux-amd64)
            target=x86_64-unknown-linux-musl
            digest=faea6f7a44be208b108a0356a889cad02491e558920276c8622cf8c9d2caca08 ;;
        Linux-aarch64 | Linux-arm64)
            target=aarch64-unknown-linux-musl
            digest=b2e6fd5c9810c7a510850c23d53b673c46c38cbdf88c20c20a4e2f2fcc6c699c ;;
        *) fail "there is no automatic setup for $system on $machine. Install with pipx instead." ;;
    esac

    temporary=$(mktemp -d)
    trap 'rm -rf "$temporary"' EXIT
    trap 'exit 130' INT TERM

    say "Installing Chess Line Interface"
    say ""
    say "[1/3] Getting the installer tools..."
    download "https://github.com/astral-sh/uv/releases/download/$UV_VERSION/uv-$target.tar.gz" \
        "$temporary/uv.tar.gz" || fail "could not download uv. Check your internet connection."
    [ "$(sha256 "$temporary/uv.tar.gz")" = "$digest" ] ||
        fail "the uv download is damaged. Please try again."
    tar -xzf "$temporary/uv.tar.gz" -C "$temporary"
    uv="$temporary/uv-$target/uv"

    say "[2/3] Installing the game, and Python if it is missing. This can take a minute..."
    export UV_TOOL_DIR="$data/runtime/tools"
    export UV_PYTHON_INSTALL_DIR="$data/runtime/python"
    export UV_CACHE_DIR="$temporary/cache"
    export UV_NO_CONFIG=1
    # --force also takes over a chess-line command that pipx installed earlier.
    "$uv" --quiet tool install --force --upgrade --link-mode copy --python '>=3.11,<3.15' \
        "${CHESS_LINE_PACKAGE:-chess-line-interface}" </dev/null ||
        fail "the game could not be installed. The lines above say why."
    bin=$("$uv" tool dir --bin)
    command="$bin/chess-line"

    say "[3/3] Setting up Stockfish for computer play and analysis..."
    engine=ready
    "$command" --setup-stockfish </dev/null || engine=missing

    say ""
    "$command" --version
    if [ "$engine" = missing ]; then
        say "The game is installed, but Stockfish is not. Two-player games work without it."
        say "To try Stockfish again, run: chess-line --setup-stockfish"
    fi
    case ":$PATH:" in
        *":$bin:"*) say "Ready. To play, type: chess-line" ;;
        *)
            # This fails when an earlier run already set it up, or for an unfamiliar shell.
            "$uv" --quiet tool update-shell </dev/null >/dev/null 2>&1 || true
            say "Ready. To play, open a new terminal and type: chess-line"
            say "If that is not found, add this folder to your PATH: $bin"
            say "Or start it here with: $command"
            ;;
    esac
}

# Running only from the last line keeps a partly downloaded script from doing anything.
main "$@"

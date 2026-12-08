#!/usr/bin/env sh
set -eu

ANVIL_HOME="${ANVIL_HOME:-$HOME/.local/share/anvil}"
BIN_DIR="${PREFIX:-$HOME/.local}/bin"
REPO_URL="${ANVIL_REPO:-https://github.com/Minecraftcon/Anvil.git}"
TAR_URL="https://github.com/Minecraftcon/Anvil/archive/refs/heads/master.tar.gz"

mkdir -p "$ANVIL_HOME" "$BIN_DIR"

if command -v git >/dev/null 2>&1; then
    if [ -d "$ANVIL_HOME/.git" ]; then
        echo "Updating Anvil in $ANVIL_HOME..."
        git -C "$ANVIL_HOME" pull --ff-only
    else
        echo "Installing Anvil to $ANVIL_HOME..."
        git clone --depth 1 "$REPO_URL" "$ANVIL_HOME"
    fi
else
    echo "Installing Anvil to $ANVIL_HOME (tarball)..."
    curl -fsSL "$TAR_URL" | tar -xz --strip-components=1 -C "$ANVIL_HOME"
fi

cat > "$BIN_DIR/anvil" <<EOF
#!/usr/bin/env sh
exec python3 "$ANVIL_HOME/anvil.py" "\$@"
EOF
chmod +x "$BIN_DIR/anvil"

"$BIN_DIR/anvil" setup

# Install Anvil agent skills
if [ -d "$ANVIL_HOME/skills" ]; then
    for skill_dir in "$HOME/.agents/skills" "$HOME/.gemini/config/skills"; do
        if [ -d "$(dirname "$skill_dir")" ]; then
            mkdir -p "$skill_dir"
            cp -r "$ANVIL_HOME/skills/"* "$skill_dir/"
        fi
    done
fi

echo "Done. Run 'anvil --help' from anywhere."

#!/usr/bin/env sh
set -eu

ANVIL_HOME="${ANVIL_HOME:-$HOME/.local/share/anvil}"
BIN_DIR="${PREFIX:-$HOME/.local}/bin"
REPO_URL="${ANVIL_REPO:-https://github.com/shado/Anvil.git}"

mkdir -p "$ANVIL_HOME" "$BIN_DIR"

if [ -d "$ANVIL_HOME/.git" ]; then
    echo "Updating Anvil in $ANVIL_HOME..."
    git -C "$ANVIL_HOME" pull --ff-only
else
    echo "Installing Anvil to $ANVIL_HOME..."
    git clone --depth 1 "$REPO_URL" "$ANVIL_HOME"
fi

cat > "$BIN_DIR/anvil" <<EOF
#!/usr/bin/env sh
exec python3 "$ANVIL_HOME/anvil.py" "\$@"
EOF
chmod +x "$BIN_DIR/anvil"

"$BIN_DIR/anvil" setup
echo "Done. Run 'anvil --help' from anywhere."

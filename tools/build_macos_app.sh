#!/bin/zsh
set -euo pipefail

project_dir="${0:A:h:h}"
build_dir="$project_dir/build-macos"
dist_dir="$project_dir/dist"
app="$dist_dir/Battlegrounds Companion.app"
contents="$app/Contents"
python_framework="${PYTHON_FRAMEWORK:-/opt/homebrew/opt/python@3.14/Frameworks/Python.framework}"
python_version="3.14"
hearthmirror_dir="$build_dir/HearthMirror"
hearthmirror_framework="${HEARTHMIRROR_FRAMEWORK:-$hearthmirror_dir/HearthMirror.framework}"
image_cache="$HOME/Library/Caches/Battlegrounds Companion/card-images"

if [[ ! -x "$python_framework/Versions/$python_version/bin/python$python_version" ]]; then
    print -u2 "Python framework not found: $python_framework"
    exit 1
fi
for target in "$build_dir" "$dist_dir"; do
    if [[ -d "$target" ]]; then
        /usr/bin/find "$target" -depth -delete
    fi
done
/bin/mkdir -p "$build_dir" "$contents/MacOS" "$contents/Resources/App" "$contents/Frameworks"

if [[ ! -f "$hearthmirror_framework/HearthMirror" ]]; then
    mirror_sha=$(tr -d '[:space:]' < "$project_dir/macos/HearthMirror-version.txt")
    /bin/mkdir -p "$hearthmirror_dir"
    /usr/bin/curl --fail --location --silent --show-error \
        "https://libs.hearthsim.net/hstracker/$mirror_sha/HearthMirror.framework.zip" \
        -o "$hearthmirror_dir/HearthMirror.framework.zip"
    /usr/bin/ditto -x -k "$hearthmirror_dir/HearthMirror.framework.zip" "$hearthmirror_dir"
fi

/usr/bin/xcrun swiftc \
    -O \
    -F "${hearthmirror_framework:h}" \
    -framework AppKit \
    -framework HearthMirror \
    -framework WebKit \
    -Xlinker -rpath -Xlinker @executable_path/../Frameworks \
    -o "$contents/MacOS/Battlegrounds Companion" \
    "$project_dir/macos/AppMain.swift"

/bin/cp "$project_dir/macos/Info.plist" "$contents/Info.plist"
/usr/bin/ditto "$python_framework" "$contents/Frameworks/Python.framework"
/usr/bin/ditto "$hearthmirror_framework" "$contents/Frameworks/HearthMirror.framework"

embedded_python="$contents/Frameworks/Python.framework/Versions/$python_version/bin/python$python_version"
embedded_version="$contents/Frameworks/Python.framework/Versions/$python_version"
original_python=$(/usr/bin/otool -L "$embedded_python" | /usr/bin/awk '/Python.framework\/Versions\/3.14\/Python/{print $1; exit}')
if [[ -n "$original_python" ]]; then
    /usr/bin/install_name_tool -change "$original_python" "@executable_path/../Python" "$embedded_python"
fi

# Homebrew's framework contains a site-packages symlink that resolves outside
# the framework. The app uses only the standard library, so remove the external
# link and development-only payload before signing.
for target in \
    "$embedded_version/lib/python$python_version/site-packages" \
    "$embedded_version/include" \
    "$embedded_version/Headers" \
    "$embedded_version/share" \
    "$embedded_version/lib/pkgconfig" \
    "$embedded_version/lib/python$python_version/test" \
    "$embedded_version/lib/python$python_version/idlelib" \
    "$embedded_version/lib/python$python_version/tkinter" \
    "$embedded_version/lib/python$python_version/ensurepip"; do
    if [[ -e "$target" || -L "$target" ]]; then
        /usr/bin/find "$target" -depth -delete 2>/dev/null || /bin/rm -f "$target"
    fi
done
for target in "$embedded_version/bin"/*; do
    if [[ "${target:t}" != "python$python_version" && "${target:t}" != "python3" ]]; then
        /usr/bin/find "$target" -depth -delete 2>/dev/null || /bin/rm -f "$target"
    fi
done
# Remove framework-level aliases whose targets were intentionally pruned, and
# reject all other external/broken links before code signing.
/usr/bin/find "$contents/Frameworks/Python.framework" -type l -print | while IFS= read -r link; do
    if [[ ! -e "$link" ]]; then
        /bin/rm -f "$link"
    fi
done

python_app_binary="$embedded_version/Resources/Python.app/Contents/MacOS/Python"
python_app_link=$(/usr/bin/otool -L "$python_app_binary" | /usr/bin/awk '/Python.framework\/Versions\/3.14\/Python/{print $1; exit}')
if [[ -n "$python_app_link" ]]; then
    /usr/bin/install_name_tool -change "$python_app_link" "@executable_path/../../../../Python" "$python_app_binary"
fi

for source in bg_companion data web assets; do
    /usr/bin/ditto "$project_dir/$source" "$contents/Resources/App/$source"
done
/bin/mkdir -p "$contents/Resources/App/assets/card-images"
PROJECT_DIR="$project_dir" IMAGE_CACHE="$image_cache" CARD_IMAGE_DESTINATION="$contents/Resources/App/assets/card-images" \
    "$python_framework/Versions/$python_version/bin/python$python_version" - <<'PY'
import json
import os
from pathlib import Path

project = Path(os.environ["PROJECT_DIR"])
cache = Path(os.environ["IMAGE_CACHE"])
destination = Path(os.environ["CARD_IMAGE_DESTINATION"])
cards = json.loads((project / "data/battlegrounds_cards.json").read_text(encoding="utf-8"))["cards"]
cards = [card for card in cards if int(card.get("duos_exclusive", 0)) <= 0]
missing = []
for card in cards:
    for kind in ("tile", "normal", "golden"):
        source = next((cache / kind / f"{card['card_id']}{suffix}" for suffix in (".png", ".jpg") if (cache / kind / f"{card['card_id']}{suffix}").is_file()), None)
        if source is None:
            missing.append(f"{kind}/{card['card_id']}")
            continue
        target = destination / kind / source.name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(source.read_bytes())
if missing:
    raise SystemExit("Missing bundled card images: " + ", ".join(missing[:20]))
print(f"Bundled {len(cards) * 3} current solo card images")
PY
/bin/cp "$image_cache/manifest.json" "$contents/Resources/App/assets/card-images/manifest.json"
/bin/cp "$project_dir/LICENSE" "$project_dir/THIRD_PARTY.md" "$contents/Resources/App/"
/usr/bin/ditto "$project_dir/THIRD_PARTY_LICENSES" "$contents/Resources/App/THIRD_PARTY_LICENSES"

/usr/bin/xattr -cr "$app"
while IFS= read -r file; do
    if /usr/bin/file "$file" | /usr/bin/grep -q 'Mach-O'; then
        /usr/bin/codesign --force --sign - "$file"
    fi
done < <(/usr/bin/find "$contents/Frameworks/Python.framework" -type f -perm -111 -print)
/usr/bin/codesign --force --sign - "$embedded_version/Resources/Python.app"
/usr/bin/codesign --force --sign - "$contents/Frameworks/Python.framework"
/usr/bin/codesign --force --sign - "$contents/Frameworks/HearthMirror.framework"
/usr/bin/codesign --force --sign - --entitlements "$project_dir/macos/BattlegroundsCompanion.entitlements" "$app"
/usr/bin/codesign --verify --deep --strict --verbose=2 "$app"

archive="$dist_dir/battlegrounds-companion-v0.1.0-macos-arm64.zip"
/usr/bin/ditto -c -k --sequesterRsrc --keepParent "$app" "$archive"
(
    cd "$dist_dir"
    /usr/bin/shasum -a 256 "${archive:t}" > SHA256SUMS.txt
)

print "Built: $app"
print "Archive: $archive"
/bin/cat "$dist_dir/SHA256SUMS.txt"

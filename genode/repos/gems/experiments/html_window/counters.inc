# Shared by both HTML hosts. Run from the Genode source root.
install_layout() {
    local pkg raw base
    # These private rules leave Sculpt's default layout unchanged. On the
    # 1920x1080 desktop allow 32 pixels at each edge and between windows.
    # The two client widths are 1024 and 800. The panel and titles fit above.
    pkg=depot/lab/pkg/duo_layouter/local
    raw=depot/lab/raw/duo_layouter/local
    base=depot/genodelabs/pkg/window_layouter/2026-10-26
    mkdir -p "$pkg" "$raw"
    cp "$base/runtime" "$pkg/"
    sed 's|^genodelabs/raw/window_layouter/.*|lab/raw/duo_layouter/local|' \
        "$base/archives" >"$pkg/archives"
    sed '/^  + assign | label_prefix: |/i\
  + assign | label_prefix: browser    | target: screen_1 | xpos: 32   | ypos: 54 | width: 1024 | height: 992 | maximized: no\
  + assign | label_prefix: panel      | target: screen_1 | xpos: 1088 | ypos: 54 | width: 800  | height: 992 | maximized: no\
  + assign | label_prefix: html_alpha | target: screen_1 | xpos: 24  | ypos: 140 | width: 464 | height: 480 | maximized: no\
  + assign | label_prefix: html_beta  | target: screen_1 | xpos: 536 | ypos: 140 | width: 464 | height: 480 | maximized: no' \
        depot/genodelabs/raw/window_layouter/2026-04-16/window_layouter.config >"$raw/window_layouter.config"
}

counter_document() {
    local role=$1 initial=$2 increment=$3 accent=$4
    sed -e "s/Local counter/Counter $role/" -e "s/>41</>$initial</" \
        -e "s/value=\"1\"/value=\"$increment\"/" -e "s/82ead4/$accent/g" \
        repos/gems/experiments/html_window/raw/index.html
}

install_pair() {
    install_layout
    install_counter alpha 41 1 82ead4
    install_counter beta 100 10 ffc765
}

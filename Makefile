PYTHON ?= python3
VENV ?= .venv
GLYPHS ?= $(VENV)/bin/glyphs
GLYPHS_APP ?= /Applications/Glyphs 4.app
GLYPHS_PYTHON ?= $(HOME)/Library/Application Support/Glyphs 4/Repositories/Python/Python.framework/Versions/Current/Python

FONT_NAME := x10y12pxDenkiChipHangul
SOURCE_DIR := sources
SOURCE := $(SOURCE_DIR)/$(FONT_NAME).glyphs
FONTS_DIR := fonts
OTF_DIR := $(FONTS_DIR)/otf
TTF_DIR := $(FONTS_DIR)/ttf
WEBFONTS_DIR := $(FONTS_DIR)/webfonts
BDF_DIR := $(FONTS_DIR)/bdf
BDF_SCRIPT := $(SOURCE_DIR)/export_bdf.py
BITMAP_SCRIPT := $(SOURCE_DIR)/embed_bitmap_strikes.py
CFF_MATRIX_SCRIPT := $(SOURCE_DIR)/fix_cff_font_matrix.py
WEB_SCRIPT := $(SOURCE_DIR)/build_webfonts.py
WEB_SUBSETS := $(SOURCE_DIR)/webfonts-subsets.json
BITMAP_SIZES := 12,24,36,48,60
EXPORT_CONFIG := $(SOURCE_DIR)/glyphs-export.json

OTF_FILE := $(OTF_DIR)/$(FONT_NAME).otf
TTF_FILE := $(TTF_DIR)/$(FONT_NAME).ttf
WOFF2_FILE := $(WEBFONTS_DIR)/$(FONT_NAME).woff2
DYNAMIC_SUBSET_DIR := $(WEBFONTS_DIR)/dynamic-subset
DYNAMIC_SUBSET_CSS := $(WEBFONTS_DIR)/$(FONT_NAME)-dynamic-subset.css
DYNAMIC_SUBSET_MIN_CSS := $(WEBFONTS_DIR)/$(FONT_NAME)-dynamic-subset.min.css
BDF_FILE := $(BDF_DIR)/$(FONT_NAME).bdf
OUTPUTS := $(OTF_FILE) $(TTF_FILE) $(WOFF2_FILE) $(DYNAMIC_SUBSET_CSS) $(DYNAMIC_SUBSET_MIN_CSS) $(BDF_FILE)

.PHONY: all setup build webfonts check check-webfonts clean

all: build

setup:
	$(PYTHON) -m venv "$(VENV)"
	"$(VENV)/bin/python" -m pip install -r requirements.txt

build: check
	@mkdir -p "$(OTF_DIR)" "$(TTF_DIR)" "$(WEBFONTS_DIR)" "$(BDF_DIR)"
	PYTHONDONTWRITEBYTECODE=1 $(GLYPHS) export --app "$(GLYPHS_APP)" --plugins '' --config "$(EXPORT_CONFIG)" \
		--format cff --container standard --output "$(OTF_DIR)" "$(SOURCE)"
	"$(VENV)/bin/python" "$(CFF_MATRIX_SCRIPT)" "$(OTF_FILE)"
	@set -e; \
		export_dir=$$(mktemp -d "$(FONTS_DIR)/.truetype.XXXXXX"); \
		trap 'rm -rf -- "$$export_dir"' EXIT; \
		PYTHONDONTWRITEBYTECODE=1 $(GLYPHS) export --app "$(GLYPHS_APP)" --plugins '' --config "$(EXPORT_CONFIG)" \
			--format tt --container standard,woff2 --output "$$export_dir" "$(SOURCE)"; \
		if ! test -s "$$export_dir/$(FONT_NAME).ttf" || ! test -s "$$export_dir/$(FONT_NAME).woff2"; then \
			echo "Glyphs did not produce both the TTF and WOFF2 exports" >&2; \
			exit 1; \
		fi; \
		mv "$$export_dir/$(FONT_NAME).ttf" "$(TTF_FILE)"; \
		mv "$$export_dir/$(FONT_NAME).woff2" "$(WOFF2_FILE)"
	PYTHONDONTWRITEBYTECODE=1 $(GLYPHS) run --app "$(GLYPHS_APP)" --python "$(GLYPHS_PYTHON)" --plugins BDF \
		"$(BDF_SCRIPT)" --input "$(SOURCE)" -- "$(BDF_FILE)"
	"$(VENV)/bin/python" "$(BITMAP_SCRIPT)" --font "$(TTF_FILE)" \
		--bdf "$(BDF_FILE)" --sizes "$(BITMAP_SIZES)"
	"$(VENV)/bin/python" "$(WEB_SCRIPT)" \
		--input "$(WOFF2_FILE)" \
		--subsets "$(WEB_SUBSETS)" \
		--output-dir "$(DYNAMIC_SUBSET_DIR)" \
		--css "$(DYNAMIC_SUBSET_CSS)" \
		--min-css "$(DYNAMIC_SUBSET_MIN_CSS)"
	@for file in $(OUTPUTS); do \
		test -s "$$file" || { echo "Missing output: $$file" >&2; exit 1; }; \
	done
	@echo "Exported OTF, TTF, WOFF2, dynamic subsets, CSS, and BDF under $(FONTS_DIR)/"

webfonts: check-webfonts
	"$(VENV)/bin/python" "$(WEB_SCRIPT)" \
		--input "$(WOFF2_FILE)" \
		--subsets "$(WEB_SUBSETS)" \
		--output-dir "$(DYNAMIC_SUBSET_DIR)" \
		--css "$(DYNAMIC_SUBSET_CSS)" \
		--min-css "$(DYNAMIC_SUBSET_MIN_CSS)"

check:
	@command -v "$(GLYPHS)" >/dev/null 2>&1 || { \
		echo "glyphs-cli is required: run 'make setup' first" >&2; \
		exit 1; \
	}
	@"$(VENV)/bin/python" -c "import fontTools, brotli" >/dev/null 2>&1 || { \
		echo "fontTools and brotli are required: run 'make setup' first" >&2; \
		exit 1; \
	}
	@test -d "$(GLYPHS_APP)" || { \
		echo "Glyphs app not found: $(GLYPHS_APP)" >&2; \
		exit 1; \
	}
	@test -f "$(GLYPHS_PYTHON)" || { \
		echo "Glyphs Python framework not found: $(GLYPHS_PYTHON)" >&2; \
		echo "Install Python in Glyphs 4 or set GLYPHS_PYTHON to the framework's Python file." >&2; \
		exit 1; \
	}

check-webfonts:
	@"$(VENV)/bin/python" -c "import fontTools, brotli" >/dev/null 2>&1 || { \
		echo "fontTools and brotli are required: run 'make setup' first" >&2; \
		exit 1; \
	}
	@test -s "$(WOFF2_FILE)" || { \
		echo "Source WOFF2 not found: $(WOFF2_FILE)" >&2; \
		exit 1; \
	}

clean:
	rm -f $(OUTPUTS)
	rm -rf "$(DYNAMIC_SUBSET_DIR)"

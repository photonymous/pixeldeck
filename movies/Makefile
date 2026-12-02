# Movies of Pixel Deck, rendered from scripts by engine.py.
# Run `make help` here, or `make -C movies help` from the top of the repository.
#
# A movie is a folder here holding scenes.py (what happens) and notes.txt
# (what its notes say, and its pacing: the top of each notes.txt says how
# to give a moment more time). This Makefile finds them by themselves: adding a
# movie needs no change here. (A movie may not take the name of a target
# below, such as help or all.)

MOVIES := $(patsubst %/scenes.py,%,$(sort $(wildcard */scenes.py)))
ONLY   := $(if $(filter 1,$(words $(MOVIES))),$(MOVIES))
MOVIE  ?= $(ONLY)
SCENE  ?=
AT     ?= 1000,3000,5000,7000
PYTHON ?= python3
PLAYER ?= $(firstword $(shell command -v mpv vlc ffplay xdg-open 2>/dev/null))

OUT     := out
PROGRAM := $(shell find ../pixeldeck -name '*.py') ../devtools/driver.py

.DEFAULT_GOAL := help
.PHONY: help all list scene stills notes script play check clean need-movie need-scene $(MOVIES)

help: ## List these targets and what they do
	@echo "Movies of Pixel Deck. Found: $(or $(MOVIES),none)"
	@echo
	@grep -E '^[a-z<>]+:.*## ' $(MAKEFILE_LIST) | sed 's/:.*## /\t/' | awk -F'\t' '{printf "  make %-9s %s\n", $$1, $$2}'
	@echo "  make <movie>   Render that movie to out/<movie>.mp4 (only if a source changed)"
	@echo
	@echo "MOVIE=<movie> picks the movie for list, scene, stills, notes and play;"
	@echo "it may be left out while there is only one movie$(if $(ONLY), (now: $(ONLY)))."
	@echo "Examples:  make $(or $(firstword $(MOVIES)),<movie>)    make scene SCENE=<scene>    make stills SCENE=<scene> AT=2500,6000"

all: $(MOVIES:%=$(OUT)/%.mp4) ## Render every movie (only those whose sources changed)

# make <movie>: one target for each movie found
$(MOVIES): %: $(OUT)/%.mp4

$(OUT)/%.mp4: %/scenes.py %/notes.txt engine.py $(PROGRAM)
	$(PYTHON) engine.py $*

list: need-movie ## List a movie's scenes, in order
	@$(PYTHON) engine.py $(MOVIE) --list

scene: need-movie need-scene ## Render one scene, SCENE=name: a video and a contact sheet in out/
	$(PYTHON) engine.py $(MOVIE) $(SCENE)

stills: need-movie need-scene ## Stills of one scene at AT=ms,ms,... side by side at 3x, in out/
	$(PYTHON) engine.py $(MOVIE) $(SCENE) --at $(AT)

notes: need-movie ## Every note of a movie in place, for checking its words: out/<movie>-notes.png
	$(PYTHON) engine.py $(MOVIE) --notes

script: need-movie ## The movie as a script to read: every note and pause with its time: out/<movie>-script.txt
	$(PYTHON) engine.py $(MOVIE) --script

play: need-movie ## Play a movie (rendering it first if a source changed)
	@$(MAKE) --no-print-directory $(OUT)/$(MOVIE).mp4
	@test -n "$(PLAYER)" || { echo "no video player found: make play PLAYER=<program>"; exit 2; }
	$(PLAYER) $(OUT)/$(MOVIE).mp4

check: ## Check every movie (or MOVIE=): notes and scenes agree, markup, font, fit, and pacing lines
	@status=0; for m in $(or $(MOVIE),$(MOVIES)); do \
		$(PYTHON) -m py_compile $$m/scenes.py && $(PYTHON) engine.py $$m --check || status=1; \
	done; exit $$status

clean: ## Remove everything rendered (out/)
	rm -rf $(OUT)

need-movie:
	@test -n "$(MOVIE)" || { echo "which movie? MOVIE=<movie>, one of: $(MOVIES)"; exit 2; }
	@test -f "$(MOVIE)/scenes.py" || { echo "no movie '$(MOVIE)'; movies: $(MOVIES)"; exit 2; }

need-scene:
	@test -n "$(SCENE)" || { echo "which scene? SCENE=<name or number> (make list shows them)"; exit 2; }

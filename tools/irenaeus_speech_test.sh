#!/bin/bash
# A/B test of the speech preprocessing for the Demonstration (docs/irenaeus-audiobook.md):
# the test chapters rendered by the current pipeline and from speech texts, then checked
# for words (pilot_check.py) and pauses (pause_check.py).
#
#   current        reading text, pilot_render.py (300-character chunks, 0.25 s between)
#   current_x2     the same with its pauses doubled (pause_stretch.py), as the slowed
#                  British elder 1 Clement book
#   speech300      speech text: a line per sentence, cuts at quotation ends and clause
#                  breaks, at most 300 characters; silences between lines by class
#   speech300_x2   the same with the pauses inside lines doubled (no new render)
#   speech500      lines of up to 500 characters
#   semicolon      speech300 with colons that don't introduce a quotation as semicolons
#   stop           ... as full stops
#
# Voice: the British elder, reference slowed to 0.80 (the slowed 1 Clement book).
# Needs the GPU: VoxCPM2 about 30 minutes, then Parakeet and Whisper for the checks.
# Resumable: run it again after an interruption. Results: out/irenaeus/test/*.txt.
#
# DRY=1 runs everything that needs no model (speech_render.py --dry-run, into its own
# cache under out/irenaeus/test_dry), to test this script.
#
# usage: tools/irenaeus_speech_test.sh        (from anywhere)
set -euo pipefail
cd "$(dirname "$0")/.."
PY=.venv-mlx/bin/python
SET='Title,2,8,27,34,43,96'
R=out/1clement_british_elder_slow
REF=$R/ref080.wav
REFTXT=$R/ref.txt
CHECK_REF=out/1clement_british_elder/ref.wav        # similarity against the unslowed voice
if [ "${DRY:-}" = 1 ]; then T=out/irenaeus/test_dry; DRYFLAG=--dry-run; else T=out/irenaeus/test; DRYFLAG=; fi
mkdir -p $T

python3 -I tools/text_subset.py out/irenaeus/irenaeus.txt $T/test.txt $SET
python3 -I tools/text_subset.py out/irenaeus/irenaeus.marked.txt $T/test.marked.txt $SET

if [ -z "$DRYFLAG" ]; then
  $PY tools/pilot_render.py voxcpm2 $T/test.txt $T/current/sections $REF $REFTXT --vox-mode prompt
  $PY tools/pause_stretch.py $T/current/sections $T/current_x2/sections 2.0 > /dev/null
fi

VARIANTS=("speech300|--limit 300" "speech500|--limit 500"
          "semicolon|--limit 300 --clause-colon semicolon" "stop|--limit 300 --clause-colon stop")
for v in "${VARIANTS[@]}"; do
  name=${v%%|*}; opts=${v#*|}
  echo "== $name"
  python3 -I tools/speech_prep.py $T/test.marked.txt $T/$name.speech.txt \
    --rules tools/irenaeus_speech_rules.tsv $opts
  $PY tools/speech_render.py $T/$name.speech.txt $T/cache $REF $REFTXT $DRYFLAG
  $PY tools/speech_assemble.py $T/$name.speech.txt $T/cache $REF $REFTXT $T/$name/sections
done
$PY tools/speech_assemble.py $T/speech300.speech.txt $T/cache $REF $REFTXT $T/speech300_x2/sections --stretch 2.0

if [ -n "$DRYFLAG" ]; then
  echo "dry run done: $T"
  exit 0
fi
$PY tools/pilot_check.py --chunk-starts $T/test.txt $CHECK_REF $T/current/sections | tee $T/check_current.txt
for v in "${VARIANTS[@]}"; do
  name=${v%%|*}
  $PY tools/pilot_check.py --chunk-starts $T/$name.speech.txt $CHECK_REF $T/$name/sections | tee $T/check_$name.txt
done
$PY tools/pause_check.py $T/test.marked.txt \
  $T/test.txt $T/current/sections  $T/test.txt $T/current_x2/sections \
  $T/speech300.speech.txt $T/speech300/sections  $T/speech300.speech.txt $T/speech300_x2/sections \
  $T/speech500.speech.txt $T/speech500/sections \
  $T/semicolon.speech.txt $T/semicolon/sections  $T/stop.speech.txt $T/stop/sections | tee $T/pauses.txt

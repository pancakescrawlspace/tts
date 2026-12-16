#!/bin/bash
# The Irenaeus audiobook from the speech text, cut at 500 characters (the A/B test's winner;
# docs/irenaeus-audiobook.md, section 9).
#
#   tools/irenaeus_book.sh VOICE STEP...
#
# VOICE: british_elder_slow (reference slowed to 0.80; may be published)
#        british_elder (the same voice, reference not slowed: about 155 wpm; may be published)
#        dyer (normal tempo; PRIVATE: personal listening only, never shared or published)
# STEP:  render  VoxCPM2, one call per line, into out/irenaeus/VOICE/cache (GPU, about 75 min)
#        finish  assemble the sections, join, encode M4B and MP3 (CPU, a few minutes).
#                GAPS=sentence=0.9,quote=0.7 changes the silences (speech_assemble.py --gaps)
#        check   pilot_check.py (words, line openings, voice) and pause_check.py (GPU, minutes)
#
# The speech text comes first:
#   python3 -I tools/speech_prep.py out/irenaeus/irenaeus.marked.txt out/irenaeus/irenaeus.speech500.txt \
#     --rules tools/irenaeus_speech_rules.tsv --limit 500
set -euo pipefail
cd "$(dirname "$0")/.."
export PYTHONUNBUFFERED=1
PY=.venv-mlx/bin/python
V=${1:?usage: tools/irenaeus_book.sh british_elder_slow|british_elder|dyer render|finish|check ...}
shift
S=out/irenaeus/irenaeus.speech500.txt
B=out/irenaeus/$V
case $V in
  british_elder_slow)
    REF=out/1clement_british_elder_slow/ref080.wav; REFTXT=out/1clement_british_elder_slow/ref.txt
    CHECK_REF=out/1clement_british_elder/ref.wav        # similarity against the unslowed voice
    OUT=out/irenaeus_british_elder_voxcpm2_slow
    COMMENT="Narrated by a synthetic voice, designed with VoxCPM2 (Apache 2.0). Translation by J. Armitage Robinson (1920), public domain." ;;
  british_elder)
    REF=out/1clement_british_elder/ref.wav; REFTXT=out/1clement_british_elder/ref.txt; CHECK_REF=$REF
    OUT=out/irenaeus_british_elder_voxcpm2
    COMMENT="Narrated by a synthetic voice, designed with VoxCPM2 (Apache 2.0). Translation by J. Armitage Robinson (1920), public domain." ;;
  dyer)
    REF=out/pilot/dyer/dyer_ref.wav; REFTXT=out/pilot/dyer/dyer_ref.txt; CHECK_REF=$REF
    OUT=out/irenaeus_dyer_voxcpm2
    COMMENT="Synthetic voice (VoxCPM2 clone). Private copy, not for distribution." ;;
  *) echo "unknown voice: $V" >&2; exit 2 ;;
esac
mkdir -p $B/cache

for step in "$@"; do
  echo "== $V: $step ($(date +%H:%M:%S))"
  case $step in
    render)
      if [ $V = british_elder_slow ] && [ -d out/irenaeus/test/cache ]; then
        # the A/B test rendered 138 lines with the same voice: the cache key covers voice and text
        for f in out/irenaeus/test/cache/*.wav out/irenaeus/test/cache/*.words.json; do
          if [ -e "$f" ] && [ ! -e "$B/cache/${f##*/}" ]; then ln "$f" "$B/cache/"; fi
        done
      fi
      $PY tools/speech_render.py $S $B/cache $REF $REFTXT ;;
    finish)
      $PY tools/speech_assemble.py $S $B/cache $REF $REFTXT $B/sections ${GAPS:+--gaps "$GAPS"}
      .venv/bin/python -I tools/join.py $B/sections $B/joined.wav $B/chapters.txt --text out/irenaeus/irenaeus.txt \
        --tag "title=The Demonstration of the Apostolic Preaching" --tag "artist=Irenaeus of Lyons" \
        --tag "album=The Demonstration of the Apostolic Preaching (tr. J. Armitage Robinson)" --tag "genre=Audiobook"
      FF=(ffmpeg -nostdin -y -hide_banner -loglevel warning -i $B/joined.wav -i $B/chapters.txt
          -map 0:a -map_metadata 1 -map_chapters 1 -metadata "comment=$COMMENT" -ac 1)
      "${FF[@]}" -c:a aac_at -b:a 64k -movflags +faststart $OUT.m4b
      "${FF[@]}" -c:a libmp3lame -b:a 64k -id3v2_version 3 $OUT.mp3
      ls -la $OUT.m4b $OUT.mp3 ;;
    check)
      $PY tools/pilot_check.py --chunk-starts $S $CHECK_REF $B/sections > $B/check.txt
      grep -v "^\s*$" $B/check.txt | head -30
      $PY tools/pause_check.py out/irenaeus/irenaeus.marked.txt $S $B/sections > $B/pauses.txt
      grep -E "wpm;|no punctuation:|less than 0.15 s:|inside words" $B/pauses.txt ;;
    *) echo "unknown step: $step" >&2; exit 2 ;;
  esac
done
echo "== $V: done ($(date +%H:%M:%S))"

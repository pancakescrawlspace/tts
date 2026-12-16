#!/bin/bash
# Against Heresies (ANF vol. 1, tr. Roberts & Rambaut): one audiobook per book, read by the
# British elder voice (VoxCPM2, reference slowed to 0.80), from a speech text cut at 500
# characters, as the Demonstration (docs/irenaeus-speech500.md). Log: docs/against-heresies.md.
#
#   tools/against_heresies_book.sh N STEP...
#
# N:     1 to 5, or test (Book I: title, Preface, Chapters 1 to 3; its lines are reused by book 1)
# STEP:  speech  reading text -> speech file (CPU, seconds)
#        render  VoxCPM2, one call per line, into out/against_heresies/british_elder_slow/cache
#                (shared by all books: the key is voice and text) (GPU, about 1 min per 2 min of audio)
#        finish  assemble the sections, join (chapter marks with the chapter titles), encode M4B
#                and MP3 (CPU, minutes). GAPS=paragraph=1.5 changes the silences (speech_assemble.py)
#        check   pilot_check.py (words, line openings, voice) and pause_check.py (GPU, minutes)
set -euo pipefail
cd "$(dirname "$0")/.."
export PYTHONUNBUFFERED=1
PY=.venv-mlx/bin/python
N=${1:?usage: tools/against_heresies_book.sh 1-5|test speech|render|finish|check ...}
shift
A=out/against_heresies
V=$A/british_elder_slow
REF=out/1clement_british_elder_slow/ref080.wav; REFTXT=out/1clement_british_elder_slow/ref.txt
CHECK_REF=out/1clement_british_elder/ref.wav        # similarity against the unslowed voice
COMMENT="Narrated by a synthetic voice, designed with VoxCPM2 (Apache 2.0). Translation by Alexander Roberts and William Rambaut, Ante-Nicene Fathers, vol. 1 (1885), public domain."
case $N in
  test) BK=1; TXT=$A/speech/test1.txt; S=$A/speech/test1.speech.txt; B=$V/test; OUT=$V/test/against_heresies_test ;;
  [1-5]) BK=$N; TXT=$A/book$N.txt; S=$A/speech/book$N.speech500.txt; B=$V/book$N
         OUT=$A/against_heresies_book${N}_british_elder_voxcpm2_slow ;;
  *) echo "unknown book: $N" >&2; exit 2 ;;
esac
ROMAN=$(echo "I II III IV V" | cut -d' ' -f$BK)
mkdir -p $V/cache $B $A/speech

for step in "$@"; do
  echo "== book $N: $step ($(date +%H:%M:%S))"
  case $step in
    speech)
      python3 -I tools/speech_prep.py $A/book$BK.txt $A/speech/book$BK.speech500.txt \
        --rules tools/against_heresies_speech.tsv --prefix "Book $BK, " --limit 500 \
        --curly-quotes --titles --parens comma
      if [ $N = test ]; then
        python3 -I tools/text_subset.py $A/book1.txt $TXT 'Title,Preface,1,2,3'
        python3 -I tools/text_subset.py $A/speech/book1.speech500.txt $S 'Title,Preface,1,2,3'
      fi ;;
    render)
      $PY tools/speech_render.py $S $V/cache $REF $REFTXT --seeds tools/against_heresies_seeds.tsv ;;
    finish)
      $PY tools/speech_assemble.py $S $V/cache $REF $REFTXT $B/sections ${GAPS:+--gaps "$GAPS"}
      .venv/bin/python -I tools/join.py $B/sections $B/joined.wav $B/chapters.txt --text $TXT --titles \
        --tag "title=Against Heresies, Book $ROMAN" --tag "artist=Irenaeus of Lyons" \
        --tag "album=Against Heresies (tr. Alexander Roberts and William Rambaut)" \
        --tag "track=$BK/5" --tag "genre=Audiobook"
      FF=(ffmpeg -nostdin -y -hide_banner -loglevel warning -i $B/joined.wav -i $B/chapters.txt
          -map 0:a -map_metadata 1 -map_chapters 1 -metadata "comment=$COMMENT" -ac 1)
      "${FF[@]}" -c:a aac_at -b:a 64k -movflags +faststart $OUT.m4b
      "${FF[@]}" -c:a libmp3lame -b:a 64k -id3v2_version 3 $OUT.mp3
      ls -la $OUT.m4b $OUT.mp3 ;;
    check)
      $PY tools/pilot_check.py --chunk-starts $S $CHECK_REF $B/sections > $B/check.txt
      grep -v "^\s*$" $B/check.txt | head -30
      $PY tools/pause_check.py $TXT $S $B/sections > $B/pauses.txt
      grep -E "wpm;|no punctuation:|less than 0.15 s:|inside words" $B/pauses.txt ;;
    *) echo "unknown step: $step" >&2; exit 2 ;;
  esac
done
echo "== book $N: done ($(date +%H:%M:%S))"

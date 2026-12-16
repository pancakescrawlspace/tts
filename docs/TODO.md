# TODO

Things waiting for René. Tick a box when it's done, or delete the line.

## *Against Heresies*: are these three sentence endings clipped? (noted 2026-12-16)

The last word of each line may be cut off: the audio is still loud where the line ends. The speech
recognisers can't judge this, so it needs a human ear. Start playing at the first time and listen to
the word in bold.

- [ ] **Book IV, Chapter 4**: play from 0:26:20, ends at 0:26:27.
      "...wherefore the law and the prophets were with them until **John**." (line `b41f5b3a`)
- [ ] **Book V, Preface**: play from 0:02:28, ends at 0:02:35.
      "...who endeavour to teach them false doctrines, and lead them away from the **truth**."
      (line `4f032140`)
- [ ] **Book V, Chapter 35**: play from 4:37:14, ends at 4:37:21.
      "...and the heavens; and there was no more place for **them**." (line `ca5db02f`)

Files: `out/against_heresies/against_heresies_book4_british_elder_voxcpm2_slow.m4b` and
`against_heresies_book5_british_elder_voxcpm2_slow.m4b` (or the `.mp3` files).

If one is clipped: add its line key and a seed offset to `tools/against_heresies_seeds.tsv`, then
render the line again and rebuild that book, as was done for Book II Chapter 17
([against-heresies.md](against-heresies.md), section 7). Or ask Claude to do it.

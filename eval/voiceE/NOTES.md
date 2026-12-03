# How voice set E was run

- 12 lines, labels written and hashed in `eval/FROZEN.txt` before recording, after the sound-based number reader was finished.
- The developer recorded them with a phone recorder app and sent them as audio files at once, so they arrived as AAC and out of script order.
- Each file was copied into an m4a container with ffmpeg (audio not re-encoded), because SIE's Whisper does not accept raw AAC.
- Each recording was paired with its line by the product and supplier heard in it (`order.json`), never by its numbers.
- A first scoring run with the wrong pairing is kept, void, in `void_first_run/`.
- Recorder-app audio is likely cleaner than a WhatsApp voice note (set D used the voice-note button).

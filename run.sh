#!/bin/bash

set -e

export ROOT_PATH=tmp
export NDS_PATH=tmp/nds
export MUS_PATH=tmp/mus
export AUDIO_PATH=tmp/samples
export CONV_AUDIO_PATH=tmp/wavsamples
export MIDI_PATH=tmp/midi
export OUTPUT_WAV=tmp/wav
export SF2_NAME=nds_game.sf2

function usage() {
    echo "-------------------------------"
    echo "NDS music ripper and flattener"
    echo ""
    echo "Usage: ./run.sh <nds_rom>"
    echo "-------------------------------"
}

if [[ $# -lt 1 ]]; then
    usage
    exit
fi

echo "[X]  Extracting nds file to path $NDS_PATH..."
if ls $ROOT_PATH >/dev/null 2>&1; then rm -r $ROOT_PATH; fi
for dir in $ROOT_PATH $NDS_PATH $MUS_PATH $AUDIO_PATH $CONV_AUDIO_PATH $MIDI_PATH $OUTPUT_WAV; do mkdir -p $dir; done
ndstool -x "$1" -d $NDS_PATH > /dev/null
NUM_MUS=$(find $NDS_PATH -name "*.mus" | wc -l)
NUM_PCM=$(find $NDS_PATH -name "*.pcm"  | wc -l)
if [[ $NUM_MUS -eq 0 ]]; then echo "[!]  No .mus files found, exiting"; exit; fi
if [[ $NUM_PCM -eq 0 ]]; then echo "[!]  No .pcm files found, exiting"; exit; fi
echo "[X]  Found music files, grabbing all"
find $NDS_PATH -name "*.mus" | while read -r line; do cp "$line" $MUS_PATH/; done
find $NDS_PATH -name "*.pcm" | while read -r line; do cp "$line" $AUDIO_PATH/; done
echo "[X]  Converting all of the raw audio files to wav"
python3 gen_xml.py $AUDIO_PATH nds_game $CONV_AUDIO_PATH
echo "[X]  Generate a SF2 using the XML and the game files"
echo -e "#!/bin/bash\ncp ../$CONV_AUDIO_PATH/* .; python pysf.py --xml2sf ../nds_game.xml ../$SF2_NAME; rm *.wav" > sf2gen.sh
chmod +x sf2gen.sh
docker run -w /files/pysf-2 -v .:/files --rm -it python:2 /files/sf2gen.sh
echo "[X]  SF2 generated at: $SF2_NAME"
echo "[X]  Converting mus files to midi"
find $MUS_PATH -name "*.mus" | while read -r line; do python3 extract.py $line $SF2_NAME -c convert --output-folder $MIDI_PATH >> log || true; done
find $MIDI_PATH -name "*.midi" | while read -r line; do filename="${line##*/}"; echo fluidsynth -ni $SF2_NAME $line -F $OUTPUT_WAV/"${filename%.*}".wav -r 44100; done

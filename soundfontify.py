#!/usr/bin/python3

import argparse
import subprocess
from pathlib import Path
from glob import glob
import xml.etree.ElementTree as ET


SAMPLE_RATE = 32000
TMP_PATH = "output"


parser = argparse.ArgumentParser(
    "soundfontify.py",
    description="Glorified bash script to create soundfont from bulk pcm files"
)
parser.add_argument("folder_path", help="Path to folder containing all the pcm files")
parser.add_argument("output_name", help="Name of resulting sf2 file")
parser.add_argument("--skip", action="store_true", default=False)
args = parser.parse_args()

if not Path(args.folder_path).exists() or not Path(args.folder_path).is_dir():
    print(f"Path at \"{args.folder_path}\" does not exist or is not a folder, sorry")
    exit

if Path(TMP_PATH).exists():
    if not Path(TMP_PATH).is_dir():
        print("Output path is a file, bailing")
        exit
    if not args.skip:
        subprocess.run(f"rm {TMP_PATH}/*", shell=True)
else:
    # Yes I know I can use OS, whatever
    subprocess.run(f"mkdir {TMP_PATH}", shell=True)

# Step 1: Create wav files for all of the pcm files
failed = 0
total = 0
files = []
for file in glob(args.folder_path + "/*.pcm"):
    total += 1
    # For some reason, needs a root note. Assume C3?
    output = Path(file).stem + ".wav"
    files.append(output)
    if not args.skip:
        a = subprocess.run(
            f"ffmpeg -f s16le -ar {SAMPLE_RATE} -ac 1 -i \"{file}\" \"{TMP_PATH}/{output}\"",
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, 
            shell=True
        )
        if a.returncode > 0:
            failed += 1
print(f"Converted: {total-failed}/{total} files")

# Step 2: Create a xml file
preroot = ET.Element("sf:pysf")
preroot.set("xmlns:sf", "hi")
preroot.set("version", "2")
root = ET.SubElement(preroot, "sf2")
isng = ET.SubElement(root, "ISNG")
isng.text = "EMU8000"
inam = ET.SubElement(root, "INAM")
inam.text = args.output_name
ifil = ET.SubElement(root, "IFIL")
majjifil = ET.SubElement(ifil, "major")
majjifil.text = "2"
minifil = ET.SubElement(ifil, "minor")
minifil.text = "1"

# All the wavetables
wavetables = ET.SubElement(root, "wavetables")
for i, file in enumerate(files):
    sample = ET.SubElement(wavetables, "wavetable")
    sampleid = ET.SubElement(sample, "id")
    sampleid.text = str(i+1)
    sample_name = ET.SubElement(sample, "name")
    sample_name.text = Path(file).stem
    sample_file = ET.SubElement(sample, "file")
    sample_file.text = file
    sample_pitch = ET.SubElement(sample, "pitch")
    sample_pitch.text = "60"
 
# Now the instruments!
instruments = ET.SubElement(root, "instruments")
for i, file in enumerate(files):
    instrument = ET.SubElement(instruments, "instrument")
    instrument_id = ET.SubElement(instrument, "id")
    instrument_id.text = str(i+1)
    instrument_name = ET.SubElement(instrument, "name")
    instrument_name.text = Path(file).stem
    zones = ET.SubElement(instrument, "zones")
    zone = ET.SubElement(zones, "zone")
    zonekeyrange = ET.SubElement(zone, "keyRange")
    zkyb = ET.SubElement(zonekeyrange, "begin")
    zkyb.text = "0"
    zkye = ET.SubElement(zonekeyrange, "end")
    zkye.text = "127"
    wavetableid = ET.SubElement(zone, "wavetableId")
    wavetableid.text = str(i+1)

# Now the programs! yay!
presets = ET.SubElement(root, "presets")
for i, file in enumerate(files):
    preset = ET.SubElement(presets, "preset")
    pname = ET.SubElement(preset, "name")
    pname.text = Path(file).stem
    pbank = ET.SubElement(preset, "bank")
    pbank.text = "0"
    ppreset = ET.SubElement(preset, "preset")
    ppreset.text = str(i)
    zones = ET.SubElement(preset, "zones")
    zone = ET.SubElement(zones, "zone")
    zonekeyrange = ET.SubElement(zone, "keyRange")
    zkyb = ET.SubElement(zonekeyrange, "begin")
    zkyb.text = "0"
    zkye = ET.SubElement(zonekeyrange, "end")
    zkye.text = "127"
    zid = ET.SubElement(zone, "instrumentId")
    zid.text = str(i+1)


ET.indent(preroot, space="  ", level=0)
tree = ET.ElementTree(preroot)
tree.write(args.output_name+".xml", encoding="utf-8", xml_declaration=True)

# Bro this is so annoying

# Step 3: Convert to sf2 hehe
# subprocess.run(f"polyphone -1 -i {sfz_path} -o {args.output_name}", shell=True)

# Step 4: Render it
#  fluidsynth -ni gm.sf2 poker.midi -F output.wav -r 44100 && ffmpeg -i output.wav -b:a 192k output.mp3

# Step 5: Pwn

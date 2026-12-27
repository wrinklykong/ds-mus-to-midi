#!/usr/bin/python3

import struct
import json
from pathlib import Path
from argparse import ArgumentParser

from midiutil.MidiFile import MIDIFile
from sf2utils.sf2parse import Sf2File

from classes import NoteInfo, Sample, VirtualFile, log_helper


TITLE_LEN = 20  # bytes reserved for the header, if it exists
HEADER_LEN = 0x568
# HEADER CONTENTS:
## 2c x 31 channels (2x16?)
SEQ_INFO_BYTES = 0x20C  # 0x774-0x568
SAMPLE_STRUCT_SIZE = 0x2c

# 0..127 L..R
# Panning is fixed for the first 12 channels (music channels)
PANNING = [ 0, 127, 127, 0, 0, 127, 127, 0, 0, 127, 127, 0, 0, 127, 127, 0 ]

def get_sf2_sample_details(sf2_path):
    with open(sf2_path, "rb") as f:
        sf2 = Sf2File(f)
    # Get all of the sample information and map them to a number
    sf2_samples = {}
    for i, sample in enumerate(sf2.samples):
        modified = sample.name + ".pcm"
        sf2_samples.update({modified: i})
    return sf2_samples


def get_sample_data(section_bytes, debug):
    # Technically, there is a 31 max sample length here
    samples = [None] * 31
    for i in range(31):
        # get a section of data
        sample_bytes = section_bytes[i*SAMPLE_STRUCT_SIZE:(i+1)*SAMPLE_STRUCT_SIZE]
        s = Sample(sample_bytes, i+1)
        if '.pcm' not in s.sname:
            if debug:
                log_helper(f"Couldn't find string 'pcm' in sample_name, skipping id={i+1}", level='DEBUG')
            continue
        samples[i] = s
    return samples


def get_seq_data(section_bytes):
    # read next bytes
    sequences = []
    found_zero = False
    VF_seq = VirtualFile(section_bytes)
    while True:
        next_byte = struct.unpack("<I", VF_seq.read(4))[0]
        if next_byte == 0:
            if found_zero:
                break
            else:
                found_zero = True
                sequences.append(0)
        else:
            sequences.append(next_byte)
    num_channels = sequences[0]
    num_sequences = sequences[1]
    sequences = sequences[2:]
    return num_channels, sequences, num_sequences


def display_seq_info(seq_info):
    header = "#| 0 0 0 0 |1 1 1 1 |2 2 2 2 |3 3 3 3 |4 4 4 4 |5 5 5 5 |6 6 6 6 |7 7 7 7 |8 8 8 8 |9 9 9 9 |A A A A |B B B B |C C C C |D D D D |E E E E |F F F F\n" + "-"*146
    contents = []
    for xnum, x in enumerate(seq_info):
        # split into 4s to add the barrier between
        split_thing = []
        volume_thing = []
        for i in range(len(x)//4):
            split_thing.append(''.join(['R ' if y.retrigger else str(y.sample_num)+' '*(2-len(str(y.sample_num))) for y in x[i*4:(i+1)*4]]))
            # volume_thing.append(''.join([str(y.volume) for y in x[i*4:(i+1)*4]]))
        contents.append('|'.join(split_thing))
    print(header)
    for cnum, c in enumerate(contents):
        print(f"{hex(cnum)[2:]}| {c}")
    print('')


def test_me(seq_info):
    for i in range(len(seq_info)):
        for c_num, channel in enumerate(seq_info[i]):
            unique_samples = []
            for n_index, note in enumerate(channel):
                if note.sample_used is not None and note.sample_used not in unique_samples:
                    unique_samples.append(note.sample_used)
            if len(unique_samples) > 1:
                print(f"[!]  Seq @: {i}.{c_num+1}; contains multiple samples: {unique_samples}")


def generate_midi_tracks(seq_info, order, output_filename, output_folder, samples, sf2_sample_map):

    def translate_sample_num_to_sf2(sample_num):
        if samples[sample_num-1] == None:
            log_helper(f"No sample referenced at pos {sample_num-1}", level="ERROR")
            return ''
        res = sf2_sample_map.get(samples[sample_num-1].sname)
        if res is None:
            log_helper(f"Failed to find sample in SF2 for sample name: {samples[sample_num-1].sname}", level="ERROR")
        return res

    # Create a new MIDI file for it ! yayy...
    num_channels = len(seq_info[0])
    mf = MIDIFile(num_channels)
    # TODO: Get the BPM somehow too
    time = 0  # start at beginning
    mf.addTempo(0, time, 120)
    # TODO: Make separate channels for these weird MIDI channels that change samples... really annoying
    for i in range(num_channels):
        mf.addTrackName(i, time, f"MIDI_Ch_{i}")
        mf.addControllerEvent(i, 0, 0, 10, PANNING[i])
    for cur_time, i in enumerate(order):
        for c_num, channel in enumerate(seq_info[i]):
            # TODO: These dont work, lol
            # go through each note and add the note info to the sequence!
            for n_index, note in enumerate(channel):
                if note.note_played == 'None':
                    # Will set the volume of an already played note if possible
                    if note.third_byte[0] == 12:
                        # TODO: This doesnt work?
                        # mf.addControllerEvent(c_num, c_num, time, 7, note.volume)
                        pass
                    continue
                pitch = note.note_played_raw
                for d_iter, d_note in enumerate(channel[n_index+1:]):
                    if d_note.retrigger or d_note.sample_used is not None:
                        # then we hit the next note, set the duration to that
                        break
                duration = (d_iter+1)/4
                # Look forward until either a new note is played or a retrigger is found OR the end of the sequence (64)
                time = cur_time*16 + (n_index/4)  # when the note strikes... split into quarters
                mf.addProgramChange(c_num, c_num, time, translate_sample_num_to_sf2(note.sample_num))
                mf.addNote(c_num, c_num, pitch, time, duration, 127)
        time += 16
    output = Path(output_folder) / f"{output_filename}.midi"
    with open(output, "wb") as f:
        mf.writeFile(f)


def get_note_info(sequence_bytes, num_channels, samples):

    notes_file = VirtualFile(sequence_bytes)

    # 6 = length of the struct
    # 64 = guessed length of the thingy
    section_size = 6 * num_channels * 64
    num_seqs = int(len(sequence_bytes) / section_size)
    notes_per_seq = section_size // 6

    sequences = []
    for i in range(num_seqs):
        seq_info = [None] * num_channels
        # split into 6 byte parts for each thing
        for _ in range(64):
            for channel in range(num_channels):
                note_bytes = notes_file.read(6)
                note_obj = NoteInfo(note_bytes, samples)
                if seq_info[channel] == None:
                    seq_info[channel] = [note_obj]
                else:
                    seq_info[channel].append(note_obj)
        sequences.append(seq_info)
    return sequences


def split_mus_file(filename):
    #   1.  The title of the track, 0x14 bytes long
    #   2.  The 31 Samples of size 0x2C * 31
    #   3.  The sequence info bytes of size 0x20C
    #   4.  The note information which is 0x774 to end of file
    with open(filename, "rb") as f:
        read_data = f.read()
    if len(read_data) < 0x774:
        log_helper("Mus file is too small, bailing", level='ERROR')
        raise Exception
    pos = TITLE_LEN
    title = read_data[0:pos].decode('utf-8').replace('\x00', '')
    sample_section = read_data[pos:pos+(31*SAMPLE_STRUCT_SIZE)]
    pos += (31 * SAMPLE_STRUCT_SIZE)
    sequence_section = read_data[pos:pos+SEQ_INFO_BYTES]
    pos += SEQ_INFO_BYTES
    note_section = read_data[pos:]
    return title, sample_section, sequence_section, note_section


def main():
    parser = ArgumentParser()
    parser.add_argument("file", help="Path to .mus file to run against")
    parser.add_argument("sf2_path", help="Path to soundfont file to base it against")
    parser.add_argument("--output-folder", help="Folder to output MIDI file to", default="./")
    parser.add_argument("-c", "--command", choices=["display", "convert", "sf2"], default='display')
    parser.add_argument("-d", "--debug", help="Enables debug logs", default=False, action='store_true')
    args = parser.parse_args()

    for f in (args.file, args.sf2_path):
        if not Path(f).exists():
            raise Exception(f"Path to file \"{f}\" does not exist")

    # Before anything, ingest the SF2 file and get the samples hmmm ?
    sf2_sample_map = get_sf2_sample_details(args.sf2_path)

    data = {}
    filename = Path(args.file).name
    output_filename = filename.removesuffix(".mus")
    log_helper(f"Processing {filename}")
    # First, split file into respected sections
    title, sample_section, sequence_section, note_section = split_mus_file(args.file)
    # Parse all sections to the correct datatypes
    #  Samples
    samples = get_sample_data(sample_section, args.debug)
    num_samples = len([s for s in samples if s is not None])
    #  Sequence info: Num channels, order, total number of sequences in data
    num_channels, order, nseqs = get_seq_data(sequence_section)
    #  Note info
    notes = get_note_info(note_section, num_channels, samples)

    section_size = 6 * num_channels * 64
    data.update({filename: {
        "TrackLen": len(note_section),
        "NumSamples": num_samples,
        "NumChannels": num_channels,
        "NumSeqs": nseqs,
        "Seqs": ', '.join(str(o) for o in order)
    }})
    if args.command == 'display':
        log_helper(f"Track results for: {filename}")
        print(json.dumps(data, indent=4))
        log_helper(f"Sequence information: {filename}")
        for pos, seq in enumerate(notes):
            log_helper(f"Sequence #{pos}")
            display_seq_info(seq)
    elif args.command == 'convert':
        generate_midi_tracks(notes, order, output_filename, args.output_folder, samples, sf2_sample_map)
        log_helper(f"Generated MIDI output to: {output_filename}.midi")
    elif args.command == 'sf2':
        get_sf2_sample_details(args.sf2_path)

main()

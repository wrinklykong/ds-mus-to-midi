#!/usr/bin/python3
import struct


NOTE_SCALE = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
EMPTY_NOTE = '--'

SAMPLE_STRUCT_FORMAT = "<22sHIIIII"
SAMPLE_STRUCT = struct.Struct(SAMPLE_STRUCT_FORMAT)

LOG_MAP = {
    'INFO': '+',
    'WARN': '!',
    'ERROR': '-',
    'DEBUG': '='
}

def log_helper(log, level='INFO'):
    print(f"[{LOG_MAP.get(level)}]  {log}")


def calculate_volume(byte):
    if byte == 0:
        return 0
    return (byte-1)*2


def calculate_note(notes):
    if notes == 255:
        return 'None'
    notes_from_c = notes // 8
    scale_num = int(notes_from_c // len(NOTE_SCALE))
    note = NOTE_SCALE[notes_from_c % len(NOTE_SCALE)]
    return note + str(scale_num)


class NoteInfo:

    ### Sample Struct
    #  2 bytes: sample number identifier
    #  2 bytes: note
    #  2 byte:  Action? (12 = play?)

    ### Action
    #  1 byte: action
    #  1 byte: value

    # action of 12 = play? value = volume
    # action of 15 

    def __init__(self, bytes, samples):
        self.start_volume = 0
        self.sample_used = None
        self.volume = 0
        # First 2 bytes refer to the sample number, typically < 31
        self.sample_num = bytes[0]+(bytes[1]*16) if bytes[0] != 0 else EMPTY_NOTE
        if self.sample_num != EMPTY_NOTE and samples[self.sample_num-1] is not None:
            self.sample_used = samples[self.sample_num-1]
            self.start_volume = self.sample_used.volume
        if bytes[1] > 0:
            print(f"bruh: {bytes[1]}")

        # number of notes after C0 * 8 (8 samples per note)
        self.second_byte = bytes[2:4]
        self.note_played = calculate_note(self.second_byte[0])
        self.retrigger = self.second_byte[1] == 1  # retriggers the same
        self.note_played_raw = self.second_byte[0] // 8 + 12
        # C0 starts at 12 for MIDI, add 12 to it to make it "midi compliant"
        self.note_played_midi = self.note_played_raw + 12
        self.third_byte = bytes[4:]
        if bytes[4] == 0xc:
            self.volume = calculate_volume(bytes[5])
        elif self.sample_num != EMPTY_NOTE or self.retrigger:
            # Then set to the original volume
            self.volume = self.start_volume
        if bytes[4] != 0xc and (bytes[4] != 0 or bytes[5] != 0):
            log_helper(f"Found unknown Note Action bytes: {hex(bytes[4])} {hex(bytes[5])}")
    
    def __str__(self):
        return f"SampleNum: {self.sample_num}, Note: {self.note_played}, Volume: {self.volume}, TB: {self.third_byte}"


class Sample:
    def __init__(self, s_bytes, snume):
        
        sname_encoded, unknown1, self.ssize, volume, self.sloops, self.sloope, unknown2 = SAMPLE_STRUCT.unpack(s_bytes)
        self.sname = sname_encoded.decode('utf-8').replace('\x00', '')
        # sloops = NDS7 - SOUNDxPNT - Sound Channel X Loopstart Register (W)
        self.volume = calculate_volume(volume)
        self.snume = snume
        # Assume its a one shot if no loop start is given (?)
        self.type = 1 if self.sloops else 2
    
    def __str__(self):
        s = [f"Sample Name: {self.sname}",
             f"Size: {self.ssize} bytes",
             f"Volume: {self.volume}",
             f"Loop start: {self.sloops}",
             f"Loop end: {self.sloope}",
             f'Section num: {self.snume}',
             f'Type: {"one shot" if self.type == 2 else "loop"}']
        return "\n\t".join(s)

class VirtualFile:
    data = None
    pos = 0
    size = -1

    def __init__(self, data):
        self.data = data
        self.size = len(data)

    def read(self, num):
        self.pos += num
        return self.data[self.pos-num:self.pos]

    def peak(self, num):
        return self.data[self.pos:self.pos+num]

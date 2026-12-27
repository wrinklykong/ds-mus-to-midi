#!/bin/bash
cp ../tmp/wavsamples/* .; python pysf.py --xml2sf ../nds_game.xml ../nds_game.sf2; rm *.wav

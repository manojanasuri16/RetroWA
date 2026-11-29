"""Fake camera: a viewfinder frame and a JPEG photo."""
import graphics
taken = []


def image_sizes(mode="RGB16"):
    return [(1600, 1200), (640, 480), (320, 240)]


def start_finder(cb, backlight_on=1, size=(240, 180)):
    cb(graphics.Image.new(size))


def stop_finder():
    pass


def release():
    pass


def take_photo(mode="RGB16", size=(640, 480), **k):
    taken.append((mode, size))
    return "\xff\xd8" + "photo" * 400 + "\xff\xd9"

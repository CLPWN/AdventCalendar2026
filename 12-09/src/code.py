import time
import board
import digitalio

button = digitalio.DigitalInOut(board.GP15)
button.direction = digitalio.Direction.INPUT
button.pull = digitalio.Pull.UP
prev = True
while True:
    curr = button.value
    if prev == True and curr == False:
        print("PUSH")
        time.sleep(0.3)
    prev = curr
    time.sleep(0.01)

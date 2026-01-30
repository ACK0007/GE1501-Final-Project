'''
Modified: 2 December 2025
By: Ahmet Kaya

Purpose: Our Failure Fest Project has 7 LEDs, 6 photoresistors, 2 servos, and an LCD screen, all of which are run by this program.
The code randomly selects targets and waits for the user to hit them using a laser pointer.
It also keeps track of their score, what round they're on, and updates the leaderboard (top 5 scores) based on how well they do.

Citations:
Some of the code was sourced from the FYELIC GitHub and edited for use in this project
Some functions and syntax were taken from Google
ChatGPT was consulted for debugging
'''

# Import all the necessary libraries
from machine import Pin, PWM, I2C
from pico_i2c_lcd import I2cLcd
from random import choice
from servo import Servo
from machine import ADC
import time


# Pins and lists of pins that were used to initialize the game
#target_led_pins = [3,4,2,5,7,6]
#target_photoresistor_pins = [26,27,28,26,27,28]
target_led_pins = [3,4,5,7]
target_photoresistor_pins = [26,27,26,27]
bonus_round_pin = 8
left_servo_pin = 0
right_servo_pin = 1
lcd_sda_pin = 12
lcd_scl_pin = 13

# Constant that are used to initialize the game object
# Makes it easy to change parameters during testing

round_time = 12.0 # How long the first round lasts
target_interval = 1.5 # How long each target stays on during the first round
min_targets = 3 # Minimum number of targets that must be hit each round for the player to make it to the next round
speed_up_constant = 0.8 # How much the game speeds up each round; round_time and target_interval are multiplied by this constant after each round

# Target class that creates photoresistor and led objects for each target
class Target():
    
    # Initialize Target object
    def __init__(self, target_led_pin: int, target_photoresistor_pin: int):
        self.led = Pin(target_led_pin, Pin.OUT)
        self.photoresistor = ADC(target_photoresistor_pin)
        self.target_photoresistor_pin = target_photoresistor_pin
        self.set_photoresistor_threshold()
        
    # Turn on target LED
    def on(self):
        self.led.on()
        
    # Turn off target LED
    def off(self):
        self.led.off()
        
    # Return photoresistor value
    def read_photoresistor(self) -> int:
        if self.target_photoresistor_pin == 28:
            return self.photoresistor.read_u16()/10
        else:
            return self.photoresistor.read_u16()
    
    # Set the photoresistor activation threshold
    def set_photoresistor_threshold(self):
        sum = 0
        for _ in range(10):
            sum += self.read_photoresistor()
            time.sleep(0.01)
        self.photoresistor_threshold = 5*sum/10
        print(self.photoresistor_threshold)


# Main class that contains all elements of gameplay
class game():
        
    # Initialize game object
    def __init__(self, round_time: int, target_interval: int, min_targets: int, speed_up_constant: float):
    
        self.round_time = round_time
        self.target_interval = target_interval
        self.min_targets = min_targets
        self.speed_up_constant = speed_up_constant
                
        self.score: int = 0
        self.targets_hit: int = 0
        self.leaderboard: [str] = []
                
        self.initialize_targets()
        self.initialize_lcd()

        self.bonus_round_led = Pin(bonus_round_pin, Pin.OUT)
        
        # Setup pin as a PWM object
        self.left_door = Servo(Pin(left_servo_pin))
        self.right_door = Servo(Pin(right_servo_pin))
        self.left_door.write(180)
        self.right_door.write(0)
        
                
        self.last_target: Target | None = None
        
        self.round_number: int = 0

    # Initializes all the targets, based on the led and photoresistor pins provided, and stores them in a list
    def initialize_targets(self):
        self.targets: [Target] = []
        for led_pin, photoresistor_pin in zip(target_led_pins, target_photoresistor_pins):
            self.targets.append(Target(led_pin, photoresistor_pin))
    
    # Initializes the LCD display
    def initialize_lcd(self):
        i2c = I2C(0, sda=Pin(lcd_sda_pin), scl=Pin(lcd_scl_pin), freq = 400000)
        I2C_ADDR = i2c.scan()[0]
        self.lcd = I2cLcd(i2c, I2C_ADDR, 2, 16)                  # 2 rows on LCD, 16 columns
        
        
    def drop_marbles(self):
        self.left_door.write(0)
        self.right_door.write(180)
        time.sleep(3)
        self.left_door.write(180)
        self.right_door.write(0)
            
    # Updates the leaderboard after a game ends
    # Leaderboard consistos of top 5 scores
    def update_leaderboard(self):
        self.leaderboard.append(str(self.score))
        self.leaderboard.sort(key=int, reverse=True)
        
        if len(self.leaderboard) > 5:
            self.leaderboard = self.leaderboard[:-1]
            
        print(self.leaderboard)
    
    # Displays each player on the leaderboard two at a time
    # Leaderboard scrolls down every 2 seconds
    def display_leaderboard(self):
        self.lcd.putstr("LEADERBOARD")
        time.sleep(2)
        self.lcd.clear()
        if len(self.leaderboard) == 1:
            self.lcd.putstr(f"1  {self.leaderboard[0]}")
            time.sleep(2)
            self.lcd.clear()
            return
        for i in range(len(self.leaderboard)-1):
            self.lcd.putstr(f"{str(i+1)}  {self.leaderboard[i]}")
            self.lcd.move_to(0,1)
            self.lcd.putstr(f"{str(i+2)}  {self.leaderboard[i+1]}")
            time.sleep(2)
            self.lcd.clear()
    
    # Display the score of the current player
    def display_score(self):
        print(self.score)
        self.lcd.clear()
        self.lcd.putstr(f"Your Score:  {self.score}")
        time.sleep(3)
        self.lcd.clear()
        
    # Displays a shrinking progress bar to show proximity to structural failure
    # One the second line of the lcd display, displays (number of targets hit) / (minimum number of targets that need to be hit to survive the round)
    def display_round_progress(self, time_elapsed: int):
        self.lcd.clear()
        percent_elapsed = time_elapsed/self.round_time
        percent_remaining = 1 - percent_elapsed
        num_char = int(16*percent_remaining)
        self.lcd.putstr(num_char*'|')
        self.lcd.move_to(0,1)
        self.lcd.putstr(f'{self.score}/{self.min_targets}')

        
        
    # Pick a random target to turn on
    # Same target can't be chosen twice in a row
    def pick_target(self):
        t = choice(self.targets)
        while t == self.last_target and self.last_target != None:
            t = choice(self.targets)
        self.last_target = t
        return t
        
    # Goes through one round of the game
    def play_round(self):
        
        bonus_points: bool = False
        targets_hit = 0
        target_start_time = round_start_time = time.time()
        target = self.pick_target()
        target.on()
        
        while time.time() - round_start_time < self.round_time:
            
            self.display_round_progress(time.time()-round_start_time)

            if time.time() - target_start_time >= self.target_interval:
                target.off()
                target_start_time = time.time()
                target = self.pick_target()
                target.on()

            if target.read_photoresistor() >= target.photoresistor_threshold:
                self.targets_hit += 1
                self.score += 2 if bonus_points else 1
                if self.targets_hit > self.min_targets:
                    bonus_points = True
                    self.bonus_round_led.on()
                    
                target.off()
                target = self.pick_target()
                target_start_time = time.time()
                target.on()
                
                
            time.sleep(0.01)
            
        for target in self.targets:
            target.off()
    
    
    # Main function of the game class
    # Goes through gameplay from start to end
    def play_game(self):
        self.round_number = 1
        self.score = 0
        self.targets_hit = 0
        self.last_target = None
        #self.initialize_targets()
        self.round_time = round_time
        self.target_interval = target_interval
        
        for target in self.targets:
            target.off()
            
        while self.targets_hit >= self.min_targets or self.round_number == 1:
            
            self.targets_hit = 0
            bonus_points = False
            self.bonus_round_led.off()
            
            self.lcd.putstr(f'ROUND {self.round_number}')
            time.sleep(3)
            self.lcd.clear()
            self.lcd.putstr('BEGIN')
            time.sleep(0.1)
            self.lcd.clear()
            
            self.play_round()

            self.display_score()
        
            self.round_time *= self.speed_up_constant
            self.target_interval *= self.speed_up_constant
            self.round_number += 1
            
            
        self.drop_marbles()            

        self.display_score()
        
        self.update_leaderboard()
        self.display_leaderboard()
        
    # Function that allows multiple games to be played
    # Player needs to hit any target to start a game
    def operate_machine(self):
        self.lcd.putstr('HIT ANY TARGET TO START')
        while True:
            while not any(map(lambda t: t.read_photoresistor() >= t.photoresistor_threshold, self.targets)):
                time.sleep(0.01)
            self.lcd.clear()
            self.play_game()
            self.lcd.putstr('HIT ANY TARGET TO START')
        
    

Game = game(round_time, target_interval, min_targets, speed_up_constant) # Create game object
Game.operate_machine() # Play game


# All the code below is for troubleshooting; just ignore it
'''
i2c = I2C(0, sda=Pin(12), scl=Pin(13), freq = 400000)
I2C_ADDR = i2c.scan()[0]
lcd = I2cLcd(i2c, I2C_ADDR, 2, 16)
lcd.putstr('hi')
time.sleep(2)'''
'''
led1 = Pin(2, Pin.OUT)
led2 = Pin(3, Pin.OUT)
led3 = Pin(4, Pin.OUT)
leds = [led1, led2, led3]
led1.off()
led2.off()
led3.off()

for led in leds:
    led.on()
    time.sleep(1)
    #led.off()
'''
'''
phr1 = ADC(26)
phr2 = ADC(27)
phr3 = ADC(28)
while True:
    print(phr1.read_u16(),phr2.read_u16(),phr3.read_u16())
    time.sleep(0.5)
'''
'''
for t in target_led_pins:
    led = Pin(t, Pin.OUT)
    led.off()
    time.sleep(0.5)'''
'''
led = Pin(2, Pin.OUT)
led2 = Pin(6, Pin.OUT)
phr = ADC(28)
led.on()
led2.on()
while True:
    print(phr.read_u16())
    time.sleep(0.5)
'''
'''led = Pin(2, Pin.OUT)
led.on()
time.sleep(2)
led.off()'''
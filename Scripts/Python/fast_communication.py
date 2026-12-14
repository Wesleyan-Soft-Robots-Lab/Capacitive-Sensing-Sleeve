""" 
Name: Miles Modeste
Date Created: 6/11/2025
Last Updated: 8/5/2025

Description:
  This script is used to communicate between the Arduino and Python. This module must be imported in xArm behavior scripts (gui handels import too). 

"""
import serial
import serial.tools.list_ports
import time
import data_logger as logger
import json
import os

def find_arduino_port():
    """
    Automatically chooses the right USB port for arduino communication. 
    """
    ports = serial.tools.list_ports.comports()
    COM = 'NONE'

    numConnect = len(ports)

    for p in ports:
        strPort = str(p)

        if 'IOUSBHostDevice' in strPort:
            splitPort = strPort.split(' ')
            COM = splitPort[0]
    return COM

COM = find_arduino_port()
FDC_SCALAR = 0x80000
CAPDAC_SCALAR = 3.125 # what is this scalar?

class Sensor:
    def __init__(self, id):
        self.id = id                # id int8 representation of [mux, port, channel]:(3,3,2 bits) (Max Individual Sensor "square pixel": 256)
        self.addr= id>>5
        self.port= id>>2 & 0b111
        self.channel = id & 0b11
        self.value = 0              # in pF
        self.loVal = 4.2
        self.touchVal = 0
        self.hiVal = 25
        self.Force = 2
        self.butterParam = 2 
        self.averageParam = 2 
        

        self.percent = 0 #
        self.isCalibrated = False

    def __str__(self):
        return f"Sensor(id={self.id}, value={self.value}, loVal={self.loVal}, hiVal={self.hiVal}, percent={self.percent}, isCalibrated={self.isCalibrated})"

    def getPercent(self, v:float)->float:   
        scale = self.hiVal - self.loVal
        if (v==0 or scale==0):
            return 0.0
        percent = (v - self.loVal) / scale * 100
        return round(percent, 2)

    def Calibrate(self):
        """ 
        Takes a window average of the lo point, then window average of hi point,
        creating our scale for percentage readings.  
        """
        self.isCalibrated = False
        print(f"Calibrating {self.id}")

        self.loVal = self.value
        
        loPointSet = False
        hpThres = 30 # universal hardpress threshold (%) 

        interval = .5 # in seconds
        windowSize = 4 # num of intervals
        window = []
        sum = 0

        print(f"Setting Low point. Don't touch for {(windowSize-len(window))*interval:.1f} seconds...")
        clock = time.time()
        while (self.isCalibrated == False):
            # wait for interval b4 update
            # TODO: replace ReadPort() with single sensor read 
            ReadPort()
            delta = time.time() - clock
            if (delta >= interval):
                # set Lo
                if not loPointSet:
                    print(f"{(windowSize-len(window))*interval:.1f} seconds...")
                    window.append(self.value)
                    sum += self.value
                    clock = time.time()
                    if len(window) > windowSize:
                        sum -= window.pop(0)
                        self.loVal = sum / len(window)
                        loPointSet = True

                        self.hiVal = self.loVal + 1000 # set hiVal to be 1000 above loVal
                        window = []
                        sum = 0
                        print(f"Setting Hi point. Hard press {self.id} for {(windowSize-len(window))*interval:.1f} seconds...")
                # set Hi
                else:                 
                    if self.value >= self.loVal+(self.loVal*hpThres/100):
                        print(f"{(windowSize-len(window))*interval:.1f} seconds...")
                        window.append(self.value)
                        sum += self.value
                        clock = time.time()
                        if len(window) > windowSize:
                            self.isCalibrated = True
                        self.hiVal = sum / len(window)
                    else:
                        print(f"Hard-press {self.id}...")
                        clock = time.time()
                        continue
        return
    def CalibrateFast(self):
        """ 
        Takes a window average of the lo point, then window average of hi point,
        creating our scale for percentage readings.  
        """
        self.isCalibrated = False
        print(f"Calibrating {self.id}")
        if not all(hasattr(self, attr) for attr in
               ("manualLoVal", "manualTouchVal", "manualHiVal")):
            print("Manual calibration required first.")
            return

        touchThreshold = (self.manualLoVal + self.manualTouchVal) / 2
        forceThreshold = (self.manualTouchVal + self.manualHiVal) / 2. #30?
        loPointSet = False
        # hpThres = 30 # universal hardpress threshold (%) 
        interval = 0.25
        windowSize = 8

        phases = ["Near Field", "Touch", "Force"]

        for phase in phases:

            window = []
            total = 0

            # Near Field starts automatically
            if phase == "Near Field":
                print(
                    f"Setting Low point. Don't touch for "
                    f"{windowSize * interval:.1f} seconds..."
                )

            # Touch and Force require automatic detection
            else:
                print(f"Waiting for {phase}...")

                while True:
                    ReadPort()

                    if phase == "Touch" and (
                        touchThreshold <= self.value < forceThreshold
                    ):
                        break

                    elif phase == "Force" and self.value >= forceThreshold:
                        break

                print(
                    f"Setting {phase} point for "
                    f"{windowSize * interval:.1f} seconds..."
                )

            # Begin recording the detected phase
            clock = time.time()

            while len(window) < windowSize:

                ReadPort()
                delta = time.time() - clock

                if delta >= interval:
                    window.append(self.value)
                    total += self.value
                    clock = time.time()

                    print(
                        f"{(windowSize - len(window)) * interval:.1f} seconds..."
                    )

            avg = total / len(window)

            if phase == "Near Field":
                self.loVal = avg

            elif phase == "Touch":
                self.touchVal = avg

            else:
                self.hiVal = avg

            print(f"{phase} average: {avg:.2f}")

        # Validate all three averages
        if not (self.loVal < self.touchVal < self.hiVal):
            print("Calibration values are not in the expected order.")
            return

        self.isCalibrated = True
        print("Fast calibration complete!")

        return

    
    def CalibrateManual(self):
            """ 
            First time calibration function. Calibration works in three phases: Force, Near field and Touch. 
            The averages of these windows will define the acceptable values. The average for Touch separates Force and 
            Near field phase. 
            """
            self.isCalibrated = False
            print(f"Calibrating {self.id}")
    
            # self.loVal = self.value
            phases = ["Near Field", "Touch", "Force"]
            interval = .25 # in seconds
            windowSize = 10 
            discardTime = 0.25
            duration = 3# num of intervals
            
            for phase in phases:

                input(f"Move into {phase} position. Press ENTER when ready...")
                window = []
                clock = time.time()
                while time.time() - clock < 3.0:

                    ReadPort()
                    elapsed = time.time() - clock

                    if discardTime <= elapsed < duration - discardTime: 
                        window.append(self.value)
                        time.sleep(interval)
                           
                print(f"{(windowSize-len(window))*interval:.1f} seconds...")
            
                if not window:
                    print(f"phase No readings collected for {phase}")
                    return
                print(window)
                avg = sum(window) / len(window)
                if phase == "Near Field":
                    self.loVal = avg
                    print(self.loVal)
                elif phase == "Touch":
                    self.touchVal = avg
                    print(self.touchVal)
                else:
                    self.hiVal = avg
                    print(self.hiVal)
                if phase == "Force":
                    force_str = input("Enter Applied force (N) or press Enter to skip\n : ").strip()
                    try:
                        self.calibrationForce = float(force_str) if force_str else None
                    except ValueError:
                        print("Not a number, skipping force.")
                        self.calibrationForce = None
                                    

            if not (self.loVal < self.touchVal < self.hiVal):
                print("Calibration values are not in the expected order.") 
                self.isCalibrated = False
                return
            self.isCalibrated = True          
                 
            return



    def SaveCalibration(self, filename="calibration_config.json"):
        """
        Saves or updates the calibration values for this sensor
        without deleting other sensors' calibration data.
        """

        if not self.isCalibrated:
            print(f"Sensor {self.id} has not been calibrated.")
            return

        # Read existing calibration data
        if os.path.exists("calibration_config.json"):
            with open("calibration_config.json", "r") as file:
                data = json.load(file)
        else:
            data = {}
    
        data[str(self.id)] = {
            "loVal": self.loVal,
            "touchVal": self.touchVal,
            "hiVal": self.hiVal,
            "butterParam": self.butterParam,
            "averageParam" : self.averageParam,
            "calibrationForce": getattr(self, "calibrationForce", None)
        }

   
        with open("calibration_config.json", "w") as file:
            json.dump(data, file, indent=4)

        print(f"Calibration saved for sensor {self.id}.")

    def RecaliberateASensor(self, filename="calibration_config.json"):

        """
        Re reads and updates all the calibration data for one sensor from a given JSON file or returns "File Not Found
        or Sensor not found if the file or sensor ID aren't present. 
        """
        self.CalibrateManual()

        if not self.isCalibrated:
            print("Calibration failed")
            return

        param_choice = input(
            "Enter 1 to update filtering parameters, or Enter to skip: "
        ).strip()
        def promptInt(prompt: str, default: int) -> int:
            """Asks for an int; returns default if input is empty or not a number."""
            raw = input(f"{prompt} [{default}]: ").strip()
            if not raw:
                return default
            try:
                return int(raw)
            except ValueError:
                print(f"Not a number, using {default}.")
                return default
        if param_choice == "1":
            if param_choice == "1":
                self.butterParam = promptInt("Butterworth param", self.butterParam)
                self.averageParam = promptInt("Moving Average param", self.averageParam)
        with open(filename, "r") as f:
            data = json.load(f)

        sensorID = str(self.id)

        if sensorID not in data:
            print(f"Sensor {sensorID} not found in JSON")
            return

        data[sensorID]["loVal"] = self.loVal
        data[sensorID]["touchVal"] = self.touchVal
        data[sensorID]["hiVal"] = self.hiVal
        data[sensorID]["calibrationForce"] = self.calibrationForce
        data[sensorID]["butterParam"] = self.butterParam
        data[sensorID]["averageParam"] = self.averageParam

        with open(filename, "w") as f:
            json.dump(data, f, indent=4)

        print(f"Sensor {sensorID} calibration updated successfully")
            
    def Update(self, value):
        """
            Updates the value reading and adjusts the percentage accordingly
        """
        self.value = value
        self.percent = self.getPercent(value)   

    def loadCalibration(self, filename: str) -> bool:
        filename = filename.strip().strip("'\"")
        if not os.path.exists(filename):
            print(f"File not found: {filename}")
            return False
        
        try:
            with open(filename, "r") as file:
                data = json.load(file)
        
        except json.JSONDecodeError:
            print(f"Error: {filename} contains invalid JSON. Re-run calibration.")
            return False

        calibration = data.get(str(self.id))
        if calibration is None:
            print(f"No calibration found for sensor {self.id}.")
            return False

        missing = [k for k in ("loVal", "touchVal", "hiVal") if k not in calibration]
        if missing:
            print(f"Sensor {self.id} entry is missing {missing}. Re-run manual calibration.")
            return False

        self.loVal = calibration["loVal"]
        self.touchVal = calibration["touchVal"]
        self.hiVal = calibration["hiVal"]
        self.butterParam = calibration.get("butterParam", self.butterParam)
        self.averageParam = calibration.get("averageParam", self.averageParam)
        self.calibrationForce = calibration.get("calibrationForce")

        self.manualLoVal = self.loVal
        self.manualTouchVal = self.touchVal
        self.manualHiVal = self.hiVal
        self.percent = self.getPercent(self.value)
        self.isCalibrated = True

        print(f"Calibration loaded for sensor {self.id}.")
        return True
"""
Methods 
""" 
def ConvertToPF(raw_value:int, capdac:int) -> float:
    """ 
    Converts raw measurement to picofarads using equation:
        Capacitance (pf) = (measurement [23:0]) / 2^19 ) + C_offset
    """
    C_offset = float(capdac) * float(CAPDAC_SCALAR)
    capacitance_pF = (float(raw_value) / float(FDC_SCALAR)) + C_offset
    return capacitance_pF

def OpenConnection(port=COM, baudrate=250000, timeout=.1)-> serial.Serial:
    """ Open serial connection to arduino. Retries until successful."""

    timestamp = time.time()
    printDelay = 5  # seconds
    while True:
        try:
            return serial.Serial(port=port, baudrate=baudrate, timeout=timeout)
        except serial.SerialException as e:
            if time.time() - timestamp > printDelay:
                timestamp = time.time()
                print(f"Error opening serial port. Check connection...")

def toSigned(value, bits):
    """ Converts an unsigned value to signed value based on bit length. """
    if value >= 2**(bits - 1):
        return value - 2**bits
    else:
        return value
         
def ReadPort() -> dict[int, Sensor]:
    """ 
    Reads from arduino and updates Sensor vals.
    
    Returns: updated dict of Sensors

    Format in bytes:
        0xAA 0xBB 2b |      n 1b    |       id 1b     | Sensor Val 3b  | *n 
        header       | sensor_count | mux | port | ch | value | capdac | ...
    """
    try:
        header1 = arduino.read(size=1)
        if header1 == b'':
            return Sensors
        if header1 == b'\xAA':
            header2 = arduino.read(size=1)
            if header2 == b'\xBB':
                payload_size = int.from_bytes(arduino.read(size=1), 'big')
                
                # reject impossible payload sizes to prevent framing errors
                if payload_size > 100:
                    return Sensors
                    
                for i in range(payload_size):
                    data = arduino.read(size=5)
                    if len(data) < 5:
                        raise ValueError("Incomplete data received.")
                    id = data[0]
                    
                    # reject any ID that falls outside this bound.
                    if id >= payload_size:
                        continue
                        
                    raw_val = toSigned((data[1] << 16) | (data[2] << 8) | data[3], 24)
                    
                    capdac = data[4] & 0b1111
                    if capdac == 30:
                        print(f"Sensor {id} capdac is 31...")
                    # val = ConvertToPF(raw_val, capdac)
                    val = ConvertToPF(raw_val, capdac=capdac)
                    
                    # create a new Sensor if the id doesn't exist in the dictionary
                    if id not in Sensors:
                        Sensors[id] = Sensor(id)
                    # update the sensor in the dictionary
                    Sensors[id].Update(val)

        """ might be useful to add algorithm to match the receive speed to the arduino's transmit speed
        this delay is proportional to the number of sensors connected. not sure by how much
        e.g. if only 4 patches no delay needed.  """
        #time.sleep(.1) 
        return Sensors
    except ValueError as ve:
        #print(f"ValueError: {ve}")
        return Sensors
    except serial.SerialException as se:
        print(se)
        return Sensors
    


"""
MAIN
"""
def Start():
    global Sensors, arduino

    Sensors = dict[int, Sensor]()

    arduino = OpenConnection()
    arduino.reset_input_buffer()
    print("Serial port opened successfully.")     

Start()

startTime = logger.startTimer()

def calibration_menu(sensors):

    print("\n========== CALIBRATION ==========")
    print("1. Calibrate Fast")
    print("2. Manual Calibrate")
    print("3. Load Calibration JSON")
    print("4. Recalibrate Single Sensor")
    print("=================================")

    while True:
        choice = input("Select option (1-4): ").strip()

        if choice in ("1", "2", "3", "4", "5", "6"):
            break

        print("Invalid option. Please choose 1-5.")


    if choice == "1":
        filename = input(
            "Reference calibration JSON [calibration_config.json]: "
        ).strip() or "calibration_config.json"

        for i, s in list(sensors.items()):
            print(f"\nFast calibrating sensor {i}")

            required = (
                "manualLoVal",
                "manualTouchVal",
                "manualHiVal"
            )

            if not all(hasattr(s, attr) for attr in required):
                if not s.loadCalibration(filename):
                    print(f"Skipping sensor {i}: no manual reference.")
                    continue

            s.CalibrateFast()

    elif choice == "2":
        for i, s in list(sensors.items()):
            print(f"\nManual calibration for sensor {i}")

            s.CalibrateManual()

            if s.isCalibrated:
                s.manualLoVal = s.loVal
                s.manualTouchVal = s.touchVal
                s.manualHiVal = s.hiVal

    elif choice == "3":
        filename = input(
            "Enter calibration JSON path [calibration_config.json]: "
        ).strip() or "calibration_config.json"

        for i, s in list(sensors.items()):
            s.loadCalibration(filename)
    elif choice == "4":
        try:
            sensorID = int(input("Enter sensor ID: ").strip())
        except ValueError:
            print("Sensor ID must be a number.")
            return

        if sensorID in sensors:
            filename = input(
                "Enter calibration JSON path [calibration_config.json]: "
            ).strip().strip("'\"") or "calibration_config.json"

            sensors[sensorID].RecaliberateASensor(filename)
        else:
            print(f"Sensor {sensorID} not found.")

    # Offer to save new full calibration
    if choice in ("1", "2", "4"):
        save = input(
            "\nSave calibration to JSON? (y/n): "
        ).strip().lower()

        if save == "y":
            filename = input(
                "Save filename [calibration_config.json]: "
            ).strip() or "calibration_config.json"

            for s in list(sensors.values()):
                if s.isCalibrated:
                    s.SaveCalibration(filename)

    print("\nCalibration setup complete!")

if __name__ == "__main__":
    print("Waiting for sensors to connect...")

    try:
        while not Sensors:
            ReadPort()
            time.sleep(0.1)

        print(f"Connected to {len(Sensors)} sensors.")

        calibration_menu(Sensors)

        while True:
            try:
                Sensors = ReadPort()
            except serial.SerialException:
                print("Serial port disconnected. Check connection...")
                arduino.close()
                time.sleep(1)
                arduino = OpenConnection()
                continue
            msg = ""
            # Create a single row list for all sensors in this timestamp
            current_time = time.perf_counter()
            elapsedTime = logger.elapsedTimeMilliseconds(startTime, current_time)
            sensorData = {}

            for i, s in Sensors.items():
                sensorData[i] = s.value
                # Add data for each sensor
                msg += f"{i}: {s.value:0.2f}pF \t"
            if msg:
                print(msg)
            # Only log if we have sensor data
            if sensorData:
                logger.logData(elapsedTime, sensorData)

    except KeyboardInterrupt:
        print("\nStopped by user.")
    finally:
        if arduino.is_open:
            arduino.close()
        print("Serial port closed.")
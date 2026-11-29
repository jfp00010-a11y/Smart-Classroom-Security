# Smart Classroom Security
**WVU Tech electrical engineering capstone · José Pérez and Will James · Advisor: Prof. Charan Litchfield**

How should a classroom access controller respond when a student approaches alone, a teacher accompanies them, or an emergency interrupts either situation? Our capstone report documents a controller, a monitoring subsystem and backup power. This repository includes the team's C console experiment, three Arduino sketches, the Raspberry Pi camera application and two design figures.

![Prototype architecture from Figure 3](prototype-architecture.png)

## Run the console demonstration
A C11 compiler is sufficient. From this folder, run:

```sh
cc -std=c11 -Wall -Wextra controller.c -o controller
./controller < demo.txt
```

For an interactive run, start `./controller` and enter `H` for help. The sample uses fictional badge values. It starts with the door sensor closed.

| Input event | Observed state | Unlock command |
|---|---|---|
| Launch Appendix A program | LOCKED | No |
| Load sample IDs and scan student S-101 | LOCKED | No |
| Scan teacher T-DEMO | UNLOCKED | Yes |
| Scan S-101 with teacher presence set | UNLOCKED | Yes |
| Activate tamper | TAMPER_LOCKDOWN | No |
| Activate emergency while tamper remains active | EMERGENCY | Yes |

[Full console run](results/console.txt) · [Demo inputs](demo.txt) · [C implementation](controller.c)

## Arduino prototype

| Sketch | Role |
|---|---|
| [Door](firmware/Door/Door.ino) | Starts unlocked, scans for the student and teacher radios in turn, reads the keypad and checks a dedicated lockdown button. |
| [Teacher](firmware/Teacher/Teacher.ino) | Sends a teacher-role message over its serial connection once per loop with a one-second delay. |
| [Student](firmware/Student/Student.ino) | Sends a student-role message over its serial connection once per loop with a one-second delay. |

To open a sketch in Arduino IDE, open the file with the same name as its folder. The sketches use SoftwareSerial. The door controller also needs the Keypad library. Copy [site_config.h.example](firmware/Door/site_config.h.example) to `firmware/Door/site_config.h` and enter the paired radio addresses and keypad codes on your own machine. The public copy omits keypad keystrokes from serial logs.

**Observed in the source:** A student message sets the door's software state to locked. A teacher message sets it to unlocked and lights the indicator. The controller looks for the two roles sequentially. Its lock and unlock helpers update a Boolean and the serial display. The sketches contain no actuator output for measuring physical door movement.

**Lockdown and evacuation:** On the Arduino, pin D7 requests lockdown and suspends Bluetooth scanning until the master keypad code clears it. In the Appendix A simulation, the emergency command requests an unlock for evacuation. The Arduino sketch implements the lockdown input. A physical evacuation release and its behavior would need separate documentation.

## Raspberry Pi camera

The [Python camera application](camera/smart_lock_camera.py) captures images with Picamera2, runs OpenCV's MobileNet SSD person detector in a separate thread and streams annotated MJPEG to a browser. The detector can save a timestamped image at most once every two seconds while a person is visible. The camera monitors the scene independently of the door controller.

| Stage | Timing in this implementation |
|---|---|
| Capture | Requests 640 × 480 at 15 frames/s. |
| Browser stream | Targets 10 frames/s. Multiple frames can show the same detection result. |
| Person detection | After processing an image, waits at least 0.35 seconds before starting the next inference. End-to-end throughput requires a timed run on the Pi. |

On a Raspberry Pi with a compatible camera, Picamera2 and an OpenCV installation with DNN support, place your MobileNet SSD Caffe files `deploy.prototxt` and `mobilenet_iter_73000.caffemodel` alongside the script. Run `python3 smart_lock_camera.py` from the camera folder. Each launch clears earlier detector-generated session photos from the adjacent `detections` folder.

For laptop viewing, the server listens on loopback on the Pi. Open an SSH tunnel from the laptop with `ssh -L 8001:127.0.0.1:8000 <user>@<pi-host>`, substituting your own login and host. Open `http://127.0.0.1:8001/` on the laptop.

## Design and implementation
![Proposed controller states from Figure 50](state-diagram.png)

The design specifies an unlocked normal startup. Appendix A initializes the controller to LOCKED. The console model uses keyboard events for badge scans and keeps teacher presence in memory. Physical proximity, camera detection and door motion need separate hardware tests. Emergency and tamper in the table describe software outputs. Actual egress and power-loss behavior depend on the hardware.

## My contribution and project credits
I co-engineered the system for Raleigh County Schools with Will James. My contributions included designing and simulating the five-state FSM in C, translating the logic to C++ for the ATmega328P, and working with two Bluetooth modules for role-based authorization. I also developed the Raspberry Pi person-detection and streaming pipeline using Python, OpenCV and MobileNet SSD.

The diagrams and console source come from the team report. The Arduino sketches and camera script are portfolio copies of the prototype source. The sample console inputs and captured output were prepared for this portfolio.

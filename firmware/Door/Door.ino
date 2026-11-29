#include <SoftwareSerial.h>
#include <Keypad.h>
#include "site_config.h"

// --- BLUETOOTH SETUP ---
SoftwareSerial BTSerial(2, 3); // RX, TX
String student_mac = STUDENT_RADIO_ADDRESS;
String teacher_mac = TEACHER_RADIO_ADDRESS;

// --- HARDWARE PINS ---
const int teacherLedPin = 10;
const int emergencyBtnPin = 7;

// --- KEYPAD SETUP ---
const byte ROWS = 4;
const byte COLS = 4;
char keys[ROWS][COLS] = {
  {'1','2','3','A'},
  {'4','5','6','B'},
  {'7','8','9','C'},
  {'*','0','#','D'}
};
// Your working reversed/swapped pins
byte rowPins[ROWS] = {5, 4, A5, A4};
byte colPins[COLS] = {A3, A2, A1, A0};
Keypad keypad = Keypad(makeKeymap(keys), rowPins, colPins, ROWS, COLS);

// --- SECURITY PASSCODES ---
String normalPassword = NORMAL_KEYPAD_CODE;
String masterPassword = MASTER_KEYPAD_CODE;
String enteredCode = "";

// --- SYSTEM STATES ---
int currentState = 0;
unsigned long previousMillis = 0;
const int searchTime = 6000;

bool emergencyLockdown = false;
bool doorIsLocked = false;

void setup() {
  Serial.begin(9600);
  BTSerial.begin(9600);

  pinMode(teacherLedPin, OUTPUT);
  pinMode(emergencyBtnPin, INPUT_PULLUP); // Button connects to GND

  unlockDoor(); // Default state
  digitalWrite(teacherLedPin, LOW);

  Serial.println("Classroom System Started. Default: UNLOCKED");
}

void loop() {
  unsigned long currentMillis = millis();

  // 1. CHECK EMERGENCY BUTTON
  if (digitalRead(emergencyBtnPin) == LOW) {
    delay(50); // Debounce
    if (digitalRead(emergencyBtnPin) == LOW) {
      if (!emergencyLockdown) {
        Serial.println("!!! EMERGENCY LOCKDOWN ACTIVATED !!!");
        emergencyLockdown = true;
        lockDoor();
        enteredCode = "";
      }
    }
  }

  // 2. CHECK KEYPAD
  char key = keypad.getKey();
  if (key) {
    enteredCode += key;

    // Once 4 digits are typed, check them
    if (enteredCode.length() == 4) {

      // Clear Emergency Lockdown
      if (emergencyLockdown && enteredCode == masterPassword) {
        Serial.println("Master Password Accepted. Lockdown Cleared.");
        emergencyLockdown = false;
        unlockDoor(); // Unlock when lockdown is cleared
      }
      // Normal Password (only works if NOT in lockdown)
      else if (!emergencyLockdown && enteredCode == normalPassword) {
        Serial.println("Password Accepted. Unlocking for 3 seconds.");
        unlockDoor();
        delay(3000);
        lockDoor();
      }
      else {
        Serial.println("Incorrect Code.");
      }
      enteredCode = ""; // Reset code entry
    }
  }

  // 3. BLUETOOTH LOGIC (Only runs if NOT in emergency lockdown)
  if (!emergencyLockdown) {
    switch (currentState) {

      case 0: // Connect to Student
        Serial.println("Looking for Student...");
        BTSerial.print("AT+CON=");
        BTSerial.println(student_mac);
        previousMillis = currentMillis;
        currentState = 1;
        break;

      case 1: // Listen for Student
        if (BTSerial.available()) {
          String response = BTSerial.readString();
          if (response.indexOf("STUDENT") > 0) {
            Serial.println(">>> STUDENT DETECTED: LOCKING DOOR <<<");
            lockDoor();
            digitalWrite(teacherLedPin, LOW);
          }
          currentState = 2;
        }
        else if (currentMillis - previousMillis > searchTime) {
          currentState = 2;
        }
        break;

      case 2: // Disconnect
        BTSerial.println("AT+DISC");
        delay(1000);
        currentState = 3;
        break;

      case 3: // Connect to Teacher
        Serial.println("Looking for Teacher...");
        BTSerial.print("AT+CON=");
        BTSerial.println(teacher_mac);
        previousMillis = currentMillis;
        currentState = 4;
        break;

      case 4: // Listen for Teacher
        if (BTSerial.available()) {
          String response = BTSerial.readString();
          if (response.indexOf("TEACHER") > 0) {
            Serial.println(">>> TEACHER DETECTED: UNLOCKING DOOR <<<");
            unlockDoor();
            digitalWrite(teacherLedPin, HIGH);

            Serial.println("Teacher is present. Standing by...");
            unsigned long teacherTimer = millis();
            // Stay here while Teacher is connected, OR until 10 seconds pass
            while(BTSerial.available() == 0 && (millis() - teacherTimer < 10000)) { }

            Serial.println("Teacher disconnected. Resetting...");
            digitalWrite(teacherLedPin, LOW);
          }
          currentState = 5;
        }
        else if (currentMillis - previousMillis > searchTime) {
          currentState = 5;
        }
        break;

      case 5: // Disconnect and loop
        BTSerial.println("AT+DISC");
        delay(1000);
        currentState = 0;
        break;
    }
  } else {
    // IF IN EMERGENCY LOCKDOWN:
    // We do not scan for Bluetooth. We just wait for the keypad.
    delay(100);
  }
}

// --- HELPER FUNCTIONS ---
void lockDoor() {
  doorIsLocked = true;
  Serial.println("[STATUS] Door is LOCKED.");
}

void unlockDoor() {
  doorIsLocked = false;
  Serial.println("[STATUS] Door is UNLOCKED.");
}

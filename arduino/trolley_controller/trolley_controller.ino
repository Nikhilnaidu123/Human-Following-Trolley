c:\Users\UNIS\Pictures\Screenshots\Screenshot 2026-12-13 095325.png/*
  Serial commands: F,<speed> | B,<speed> | L,<speed> | R,<speed> | S,0
  Supports L298N, L293D, and BTS7960 through compile-time motor driver selection.
*/

#define MOTOR_L298N 1
#define MOTOR_L293D 2
#define MOTOR_BTS7960 3

#define MOTOR_DRIVER MOTOR_L298N

// Common L298N/L293D connections
#define IN1 5
#define IN2 6
#define IN3 9
#define IN4 10

// BTS7960 alternate connections
#define RPWM 5
#define LPWM 6
#define RPWM_RIGHT 9
#define LPWM_RIGHT 10

#define TRIG_PIN 11
#define ECHO_PIN 12

const unsigned long commandTimeoutMs = 500;
const unsigned int obstacleDistanceCm = 25;
const size_t commandBufferSize = 24;
char commandBuffer[commandBufferSize];
size_t commandLength = 0;
bool commandOverflow = false;
unsigned long lastCommandTime = 0;

void setLeftMotor(int speed) {
#if MOTOR_DRIVER == MOTOR_BTS7960
  speed = constrain(speed, -255, 255);
  analogWrite(LPWM, speed < 0 ? -speed : 0);
  analogWrite(RPWM, speed > 0 ? speed : 0);
#else
  speed = constrain(speed, -255, 255);
  if (speed >= 0) {
    analogWrite(IN1, speed);
    analogWrite(IN2, 0);
  } else {
    analogWrite(IN1, 0);
    analogWrite(IN2, -speed);
  }
#endif
}

void setRightMotor(int speed) {
#if MOTOR_DRIVER == MOTOR_BTS7960
  speed = constrain(speed, -255, 255);
  analogWrite(LPWM_RIGHT, speed < 0 ? -speed : 0);
  analogWrite(RPWM_RIGHT, speed > 0 ? speed : 0);
#else
  speed = constrain(speed, -255, 255);
  if (speed >= 0) {
    analogWrite(IN3, speed);
    analogWrite(IN4, 0);
  } else {
    analogWrite(IN3, 0);
    analogWrite(IN4, -speed);
  }
#endif
}

void stopMotors() {
  setLeftMotor(0);
  setRightMotor(0);
}

void moveForward(int speed) {
  setLeftMotor(speed);
  setRightMotor(speed);
}

void moveBackward(int speed) {
  setLeftMotor(-speed);
  setRightMotor(-speed);
}

void turnLeft(int speed) {
  setLeftMotor(-speed);
  setRightMotor(speed);
}

void turnRight(int speed) {
  setLeftMotor(speed);
  setRightMotor(-speed);
}

unsigned int readUltrasonicCm() {
  digitalWrite(TRIG_PIN, LOW);
  delayMicroseconds(2);
  digitalWrite(TRIG_PIN, HIGH);
  delayMicroseconds(10);
  digitalWrite(TRIG_PIN, LOW);
  unsigned long duration = pulseIn(ECHO_PIN, HIGH, 25000);
  if (duration == 0) return 400;
  return duration * 0.034 / 2;
}

bool parseCommand(const char *line, char &code, int &speed) {
  if (line[0] == '\0' || line[1] != ',') return false;
  code = line[0];
  if (code != 'F' && code != 'B' && code != 'L' && code != 'R' && code != 'S') {
    return false;
  }

  if (line[2] == '\0') return false;
  int parsedSpeed = 0;
  for (size_t index = 2; line[index] != '\0'; index++) {
    if (line[index] < '0' || line[index] > '9') return false;
    int digit = line[index] - '0';
    if (parsedSpeed > (255 - digit) / 10) return false;
    parsedSpeed = parsedSpeed * 10 + digit;
  }
  if (code == 'S' && parsedSpeed != 0) return false;

  speed = (int)parsedSpeed;
  return true;
}

void processCommand(char *line) {
  char code = '\0';
  int speed = 0;
  if (!parseCommand(line, code, speed)) {
    stopMotors();
    Serial.println("ERR");
    return;
  }

  lastCommandTime = millis();
  if (code == 'S' || speed == 0) {
    stopMotors();
    Serial.println("OK");
    return;
  }

  if (readUltrasonicCm() < obstacleDistanceCm) {
    stopMotors();
    Serial.println("OBSTACLE");
    return;
  }

  if (code == 'F') moveForward(speed);
  else if (code == 'B') moveBackward(speed);
  else if (code == 'L') turnLeft(speed);
  else if (code == 'R') turnRight(speed);
  Serial.println("OK");
}

void setup() {
  Serial.begin(115200);
  pinMode(IN1, OUTPUT);
  pinMode(IN2, OUTPUT);
  pinMode(IN3, OUTPUT);
  pinMode(IN4, OUTPUT);
  pinMode(TRIG_PIN, OUTPUT);
  pinMode(ECHO_PIN, INPUT);
  stopMotors();
  lastCommandTime = millis();
}

void loop() {
  while (Serial.available() > 0) {
    char incoming = (char)Serial.read();
    if (incoming == '\r') continue;

    if (incoming == '\n') {
      if (commandOverflow) {
        stopMotors();
        Serial.println("ERR");
      } else {
        commandBuffer[commandLength] = '\0';
        processCommand(commandBuffer);
      }
      commandLength = 0;
      commandOverflow = false;
    } else if (!commandOverflow) {
      if (commandLength < commandBufferSize - 1) {
        commandBuffer[commandLength++] = incoming;
      } else {
        commandOverflow = true;
        stopMotors();
      }
    }
  }

  if (millis() - lastCommandTime > commandTimeoutMs) {
    stopMotors();
  }
}

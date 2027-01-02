
#include "esp_camera.h"

// ---------------- COLOR DETECTION TUNING ----------------
// Starting points only: tune under the final, stable lighting and recalibrate
// color profiles after changing them. Values and effective ranges are sensor-specific.
constexpr int CAMERA_EXPOSURE = 26;   // Manual sensor exposure; lower if clipped.
constexpr int CAMERA_GAIN = 1;         // Manual sensor gain; increase if too dark.
constexpr int OV2640_RED_WB_GAIN = 0x65;
constexpr int OV2640_GREEN_WB_GAIN = 0x41;
constexpr int OV2640_BLUE_WB_GAIN = 0x36;
constexpr int CAMERA_WB_MODE = 2;      // Fixed preset: 1 sunny, 2 cloudy, 3 office, 4 home.
constexpr int CAMERA_BRIGHTNESS = 1;   // Common range -2..2.
constexpr int CAMERA_CONTRAST = 0;     // Common range -2..2.
constexpr int CAMERA_SATURATION = 0;   // Common range -2..2.
static_assert(CAMERA_WB_MODE >= 1 && CAMERA_WB_MODE <= 4,
              "Choose a fixed white balance preset (1..4)");

// ---------------- CAMERA PINS ----------------

#define PWDN_GPIO_NUM     -1
#define RESET_GPIO_NUM    -1
#define XCLK_GPIO_NUM     10
#define SIOD_GPIO_NUM     40
#define SIOC_GPIO_NUM     39

#define Y9_GPIO_NUM       48
#define Y8_GPIO_NUM       11
#define Y7_GPIO_NUM       12
#define Y6_GPIO_NUM       14
#define Y5_GPIO_NUM       16
#define Y4_GPIO_NUM       18
#define Y3_GPIO_NUM       17
#define Y2_GPIO_NUM       15

#define VSYNC_GPIO_NUM    38
#define HREF_GPIO_NUM     47
#define PCLK_GPIO_NUM     13


// ---------------- CAMERA INITIALIZATION ----------------

bool startCamera() {

    camera_config_t config = {};

    config.ledc_channel = LEDC_CHANNEL_0;
    config.ledc_timer = LEDC_TIMER_0;

    config.pin_d0 = Y2_GPIO_NUM;
    config.pin_d1 = Y3_GPIO_NUM;
    config.pin_d2 = Y4_GPIO_NUM;
    config.pin_d3 = Y5_GPIO_NUM;
    config.pin_d4 = Y6_GPIO_NUM;
    config.pin_d5 = Y7_GPIO_NUM;
    config.pin_d6 = Y8_GPIO_NUM;
    config.pin_d7 = Y9_GPIO_NUM;

    config.pin_xclk = XCLK_GPIO_NUM;
    config.pin_pclk = PCLK_GPIO_NUM;
    config.pin_vsync = VSYNC_GPIO_NUM;
    config.pin_href = HREF_GPIO_NUM;

    config.pin_sccb_sda = SIOD_GPIO_NUM;
    config.pin_sccb_scl = SIOC_GPIO_NUM;

    config.pin_pwdn = PWDN_GPIO_NUM;
    config.pin_reset = RESET_GPIO_NUM;

    config.xclk_freq_hz = 10000000;
    config.pixel_format = PIXFORMAT_JPEG;

    config.frame_size = FRAMESIZE_QVGA;
    config.jpeg_quality = 15;
    config.fb_count = 1;

    config.grab_mode = CAMERA_GRAB_WHEN_EMPTY;

    config.fb_location = psramFound()
        ? CAMERA_FB_IN_PSRAM
        : CAMERA_FB_IN_DRAM;

    //Serial.println("[CAMERA] Initializing...");

    esp_err_t err = esp_camera_init(&config);

    if (err != ESP_OK) {
        Serial.printf("[CAMERA] Init error: 0x%x\n", err);
        return false;
    }

    // esp_camera_deinit() resets these settings after every capture. Apply them
    // before acquiring a frame, and fail closed if a sensor rejects a setting.
    sensor_t *sensor = esp_camera_sensor_get();
    if (!sensor ||
        sensor->set_exposure_ctrl(sensor, 0) != 0 ||
        sensor->set_aec2(sensor, 0) != 0 ||
        sensor->set_aec_value(sensor, CAMERA_EXPOSURE) != 0 ||
        sensor->set_gain_ctrl(sensor, 0) != 0 ||
        sensor->set_agc_gain(sensor, CAMERA_GAIN) != 0 ||
        sensor->set_whitebal(sensor, 0) != 0 ||
        // Apply fixed gains while leaving the automatic WB algorithm disabled.
        sensor->set_awb_gain(sensor, 1) != 0 ||
        sensor->set_wb_mode(sensor, CAMERA_WB_MODE) != 0 ||
        sensor->id.PID != OV2640_PID ||
        sensor->set_reg(sensor, 0x00cc, 0xff, OV2640_RED_WB_GAIN) != 0 ||
        sensor->set_reg(sensor, 0x00cd, 0xff, OV2640_GREEN_WB_GAIN) != 0 ||
        sensor->set_reg(sensor, 0x00ce, 0xff, OV2640_BLUE_WB_GAIN) != 0 ||
        sensor->set_brightness(sensor, CAMERA_BRIGHTNESS) != 0 ||
        sensor->set_contrast(sensor, CAMERA_CONTRAST) != 0 ||
        sensor->set_saturation(sensor, CAMERA_SATURATION) != 0 ||
        sensor->get_reg(sensor, 0x00c3, 0x0c) != 0x04 ||
        sensor->get_reg(sensor, 0x00c7, 0x40) != 0x40 ||
        sensor->get_reg(sensor, 0x00cc, 0xff) != OV2640_RED_WB_GAIN ||
        sensor->get_reg(sensor, 0x00cd, 0xff) != OV2640_GREEN_WB_GAIN ||
        sensor->get_reg(sensor, 0x00ce, 0xff) != OV2640_BLUE_WB_GAIN) {
        esp_camera_deinit();
        return false;
    }

    //Serial.println("[CAMERA] Initialized.");

    return true;
}


// ---------------- CAPTURE PHOTO ----------------

void capturePhoto() {

    // Initialize camera on demand
    if (!startCamera()) {
        Serial.println("CAPTURE_ERROR");
        return;
    }

    // Give camera sensor some time
    delay(200);

    // Discard first frame (sensor warm-up)
    camera_fb_t *warmup = esp_camera_fb_get();

    if (warmup) {
        esp_camera_fb_return(warmup);
    }

    // Capture actual image, retry up to 3 times
    camera_fb_t *fb = nullptr;

    for (int attempt = 0; attempt < 3; attempt++) {

        fb = esp_camera_fb_get();

        if (fb) {
            break;
        }

        //Serial.printf("[CAMERA] Capture retry %d\n", attempt + 1);
        delay(150);
    }

    if (!fb) {
        Serial.println("CAPTURE_ERROR");
        esp_camera_deinit();
        return;
    }

    // Send image size
    Serial.printf("IMG %u\n", (unsigned int)fb->len);

    // Send binary JPEG data
    Serial.write(fb->buf, fb->len);
    Serial.flush();

    // Release framebuffer
    esp_camera_fb_return(fb);

    // Close camera, like in your previous working code
    esp_camera_deinit();

    //Serial.println("[CAMERA] Capture completed.");
}


// ---------------- SETUP ----------------

void setup() {

    Serial.begin(115200);

    delay(1000);

    //Serial.println("ESP32 CAMERA USB SERVER READY");
}


// ---------------- LOOP ----------------

void loop() {

    if (Serial.available()) {

        String command = Serial.readStringUntil('\n');
        command.trim();

        if (command == "CAPTURE") {

            capturePhoto();

        }
    }
}

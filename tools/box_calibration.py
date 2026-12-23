import cv2

IMAGE_PATH = "/Users/pawelpolrolniczak/Downloads/image.jpg"  # Update with your image filename
img = cv2.imread(IMAGE_PATH)
if img is None:
    raise FileNotFoundError(f"Could not load image at {IMAGE_PATH}")

clone = img.copy()
start_pt = None
drawing = False


def on_mouse(event, x, y, flags, param):
    global start_pt, drawing, img

    if event == cv2.EVENT_LBUTTONDOWN:
        start_pt = (x, y)
        drawing = True

    elif event == cv2.EVENT_MOUSEMOVE and drawing:
        temp = clone.copy()
        cv2.rectangle(temp, start_pt, (x, y), (0, 255, 0), 1)
        cv2.imshow("Box Calibrator", temp)

    elif event == cv2.EVENT_LBUTTONUP and drawing:
        drawing = False
        # Normalize corners regardless of which direction you dragged
        x_min, x_max = sorted([start_pt[0], x])
        y_min, y_max = sorted([start_pt[1], y])

        cv2.rectangle(clone, (x_min, y_min), (x_max, y_max), (0, 255, 0), 2)
        cv2.imshow("Box Calibrator", clone)

        print(f"- [{x_min}, {y_min}] is the top-left corner.")
        print(f"- [{x_max}, {y_max}] is the bottom-right corner.")
        print(f"Array: [[{x_min}, {y_min}], [{x_max}, {y_max}]]\n")


cv2.namedWindow("Box Calibrator")
cv2.setMouseCallback("Box Calibrator", on_mouse)
cv2.imshow("Box Calibrator", img)

print("Drag to draw boxes | Press 'r' to reset | Press 'q' or ESC to quit.\n")
while True:
    key = cv2.waitKey(1) & 0xFF
    if key == ord("r"):
        clone = img.copy()
        cv2.imshow("Box Calibrator", clone)
    elif key in (ord("q"), 27):
        break

cv2.destroyAllWindows()

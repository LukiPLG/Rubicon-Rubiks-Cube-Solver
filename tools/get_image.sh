ssh -t rubik-rpi '
    cd /home/student/Rubicon-Rubiks-Cube-Solver
    source .venv/bin/activate
    mkdir -p out
    rm -f out/image.jpg
    python3 tools/capture_camera.py --output out/image.jpg >&2
'
ssh rubik-rpi -e none -t "base64 /home/student/Rubicon-Rubiks-Cube-Solver/out/image.jpg" | base64 -d > ~/Downloads/image.jpg
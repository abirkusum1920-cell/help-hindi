B=~/blender/blender
for s in a b c; do
  mkdir -p lab-out/$s
  ( time xvfb-run -a -s "-screen 0 1280x1024x24" $B -b -P render3d/scene.py -- ~/rocketbox lab/shots/$s.json lab-out/$s 1 40 ) 2>&1 | grep -v "^Fra:\|Rendering\|Synchron\|Updating\|Compiling" | tail -25
  ffmpeg -y -loglevel error -framerate 24 -i lab-out/$s/f%05d.jpg -c:v libx264 -pix_fmt yuv420p -crf 23 lab-out/$s.mp4
  find lab-out/$s -name "f*.jpg" ! -name "f00001.jpg" ! -name "f00020.jpg" ! -name "f00040.jpg" -delete
done
ls -la lab-out lab-out/*

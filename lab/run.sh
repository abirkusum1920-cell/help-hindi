B=~/blender/blender
for s in a b c; do
  mkdir -p lab-out/$s
  ( time xvfb-run -a -s "-screen 0 1280x1024x24" $B -b -P render3d/scene.py -- ~/rocketbox lab/shots/$s.json lab-out/$s 1 48 ) 2>&1 | grep -v "^Fra:\|Rendering\|Synchron\|Updating\|Compiling" | tail -25
  ffmpeg -y -loglevel error -framerate 24 -i lab-out/$s/f%05d.jpg -c:v libx264 -pix_fmt yuv420p -crf 23 lab-out/$s.mp4
  rm -f lab-out/$s/f000{0[2-9],1[0-9],2[0-3],2[5-9],3[0-9],4[0-7]}.jpg
done
ls -la lab-out lab-out/*

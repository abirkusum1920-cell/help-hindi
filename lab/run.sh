B=~/blender/blender
fail=0
for s in a b c d; do
  mkdir -p lab-out/$s
  ( time xvfb-run -a -s "-screen 0 1280x1024x24" $B -b -P render3d/scene.py -- ~/rocketbox lab/shots/$s.json lab-out/$s 1 40 19 ) 2>&1 | grep -v "^Fra:\|Rendering\|Synchron\|Updating\|Compiling" | tail -25
  ls lab-out/$s/f00020.jpg > /dev/null || fail=1
done
ls -la lab-out lab-out/*
exit $fail

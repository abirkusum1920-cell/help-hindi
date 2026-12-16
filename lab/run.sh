B=~/blender/blender
fail=0
for f in lab/shots/*.json; do
  s=$(basename $f .json)
  mkdir -p lab-out/$s
  xvfb-run -a -s "-screen 0 1280x1024x24" $B -b -P render3d/scene.py -- ~/rocketbox $f lab-out/$s 20 20 2>&1 | grep -iE "error|Traceback|DONE" | tail -8
  ls lab-out/$s/f00020.jpg > /dev/null || { echo "FAIL $s"; fail=1; }
done
exit 0

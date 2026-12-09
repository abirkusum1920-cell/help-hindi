B=~/blender/blender
$B -b -P render3d/probe.py -- ~/rocketbox lab-out CYCLES8 2>&1 | grep -v "^Fra:\|Sample\|Rendering\|Synchron\|Updating" | tail -70
xvfb-run -a -s "-screen 0 1280x1024x24" $B -b -P render3d/probe.py -- ~/rocketbox lab-out EEVEE4 2>&1 | grep "sec_per_frame" 
xvfb-run -a -s "-screen 0 1280x1024x24" $B -b -P render3d/probe.py -- ~/rocketbox lab-out WORKBENCH 2>&1 | grep "sec_per_frame"

"""M1c-5: thin dark lines along the edges of things, drawn over the picture
from how far away each point of it is: where that jumps (a thing in front
of another) or bends (two faces meeting). One pass over the screen; nothing
in the scene knows of it.
"""

from __future__ import annotations

INK = (0.36, 0.33, 0.38)  # times the color under the line: darker, not black
STRENGTH = 0.85
FADE_M = (6.0, 45.0)  # the lines fade out over these distances

VERTEX = """#version 130
in vec4 p3d_Vertex;
in vec2 p3d_MultiTexCoord0;
uniform mat4 p3d_ModelViewProjectionMatrix;
out vec2 uv;
void main() {
  gl_Position = p3d_ModelViewProjectionMatrix * p3d_Vertex;
  uv = p3d_MultiTexCoord0;
}
"""
FRAGMENT = """#version 130
in vec2 uv;
out vec4 color;
uniform sampler2D picture;
uniform sampler2D depth;
uniform vec2 near_far;
uniform vec3 ink;
uniform vec3 strength;  // how strong; where it starts to fade, where it is gone

// One over the distance: along any flat face it changes evenly over the
// screen, so a face is never a line however it leans.
float closeness(vec2 at) {
  float d = texture(depth, at).r;
  return 1.0 / near_far.x - d * (1.0 / near_far.x - 1.0 / near_far.y);
}

void main() {
  vec2 px = 1.0 / vec2(textureSize(depth, 0));
  float here = closeness(uv);
  float across = closeness(uv + vec2(px.x, 0)) + closeness(uv - vec2(px.x, 0)) - 2.0 * here;
  float up = closeness(uv + vec2(0, px.y)) + closeness(uv - vec2(0, px.y)) - 2.0 * here;
  // Nearer than both sides of it (an edge, a thing before another): the
  // line is on the near thing only, one point wide, or steps seen along
  // their tops would be all line. Farther (a corner between two walls): a
  // weaker one, and none behind the edge of something nearer.
  float edge = smoothstep(0.0018, 0.007, -min(across, up) / here);
  float corner = max(across, up) / here;
  corner = smoothstep(0.0018, 0.007, corner) * (1.0 - smoothstep(0.03, 0.06, corner));
  float line = max(edge, 0.7 * corner);
  float metres = 1.0 / here;
  line *= strength.x * (1.0 - smoothstep(strength.y, strength.z, metres));
  vec3 seen = texture(picture, uv).rgb;
  color = vec4(mix(seen, seen * ink, line), 1.0);
}
"""


class Outline:
    """Over everything the window's 3D camera sees (not the writing and the
    buttons, drawn after it)."""

    def __init__(self, base) -> None:
        from direct.filter.FilterManager import FilterManager
        from panda3d.core import FrameBufferProperties, Shader, Texture

        self.filters = FilterManager(base.win, base.cam)
        picture, depth = Texture("picture"), Texture("depth")
        # Sixteen bits (what it gets unless asked) are too coarse: lines all
        # over a wall seen from afar.
        depth.setFormat(Texture.FDepthComponent24)
        wanted = FrameBufferProperties()
        wanted.setDepthBits(24)
        self.quad = self.filters.renderSceneInto(colortex=picture, depthtex=depth, fbprops=wanted)
        for texture in (picture, depth):
            texture.setMinfilter(Texture.FTNearest)
            texture.setMagfilter(Texture.FTNearest)
            texture.setWrapU(Texture.WMClamp)
            texture.setWrapV(Texture.WMClamp)
        lens = base.camLens
        self.quad.setShader(Shader.make(Shader.SL_GLSL, VERTEX, FRAGMENT))
        self.quad.setShaderInputs(
            picture=picture, depth=depth, near_far=(lens.getNear(), lens.getFar()), ink=INK, strength=(STRENGTH, *FADE_M)
        )

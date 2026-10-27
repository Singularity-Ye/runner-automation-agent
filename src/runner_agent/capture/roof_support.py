"""Read-only support geometry for this browser game, not a YOLO prediction.

Coordinates are game world units; forward is negative Z. The snapshot is read
in the same JS evaluation as the bitmap and other status fields.
"""

ROOF_SUPPORT_JS = """() => {
    const g = window.game, b = g?.hero?.body;
    if (!b || !Array.isArray(g.physics?.entities) || b.bottom < 20) return null;
    const solid = g.physics.entities.filter(e => e !== g.hero && e._worldActive &&
        e.body && !e.body.trigger && !e.body.ghost && !e.body.deco &&
        e.body.right >= b.left && e.body.left <= b.right &&
        e.body.back >= b.z-200 && e.body.front <= b.z+30);
    return {
        source:'browser-physics-v1', sample_ms:performance.now(),
        x:b.x, z:b.z, foot_y:b.bottom, half_depth:b.depth/2,
        half_width:b.width/2, height:b.height,
        jumping:g.hero.jump.isJumping, rolling:g.hero.roll.isRolling,
        jump_height:g.hero.jump.jumpHeight,
        boosted:g.hero.sneakers._activated || g.hero.hoverboard.isOn() ||
            g.hero.pogo.isOn() || g.hero.jetpack.isOn(),
        can_jump:b.canJump,
        solids:solid.map(e => ({id:String(e.UID), left:e.body.left, right:e.body.right,
            front:e.body.front, back:e.body.back, top:e.body.top, bottom:e.body.bottom,
            velocity_z:e.body.velocity.z*60}))
    };
}"""

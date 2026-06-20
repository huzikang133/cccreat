"""Panda3D 3D 小游戏 Demo — 极简打怪"""
from direct.showbase.ShowBase import ShowBase  # type: ignore
from direct.task import Task  # type: ignore
from direct.gui.OnscreenText import OnscreenText  # type: ignore
from panda3d.core import (Vec3, Vec4, AmbientLight, DirectionalLight,  # type: ignore
                          TextNode, CardMaker, LineSegs, GeomNode,
                          GeomVertexFormat, GeomVertexData, Geom,
                          GeomTriangles, GeomVertexWriter, NodePath)
import random
import math

# ============ 程序化几何体工具函数 ============


def _make_box(name, sx, sy, sz, r, g, b, a=1):
    """生成立方体"""
    format = GeomVertexFormat.get_v3n3cpt2()
    vdata = GeomVertexData(name, format, Geom.UHStatic)
    vdata.set_num_rows(24)

    pos = GeomVertexWriter(vdata, 'vertex')
    nrm = GeomVertexWriter(vdata, 'normal')
    clr = GeomVertexWriter(vdata, 'color')

    hx, hy, hz = sx / 2, sy / 2, sz / 2
    verts = [
        # front, back, left, right, top, bottom
        ((-hx, -hy, hz), (hx, -hy, hz), (hx, hy, hz), (-hx, hy, hz), (0, 0, 1)),
        ((hx, -hy, -hz), (-hx, -hy, -hz), (-hx, hy, -hz), (hx, hy, -hz), (0, 0, -1)),
        ((-hx, -hy, -hz), (-hx, -hy, hz), (-hx, hy, hz), (-hx, hy, -hz), (-1, 0, 0)),
        ((hx, -hy, hz), (hx, -hy, -hz), (hx, hy, -hz), (hx, hy, hz), (1, 0, 0)),
        ((-hx, hy, hz), (hx, hy, hz), (hx, hy, -hz), (-hx, hy, -hz), (0, 1, 0)),
        ((-hx, -hy, -hz), (hx, -hy, -hz), (hx, -hy, hz), (-hx, -hy, hz), (0, -1, 0)),
    ]
    for face in verts:
        n = face[4]
        for i in range(4):
            pos.add_data3(*face[i])
            nrm.add_data3(*n)
            clr.add_data4(r, g, b, a)

    tris = GeomTriangles(Geom.UHStatic)
    for i in range(6):
        b = i * 4
        tris.add_vertices(b, b + 1, b + 2)
        tris.add_vertices(b, b + 2, b + 3)

    geom = Geom(vdata)
    geom.add_primitive(tris)
    node = GeomNode(name)
    node.add_geom(geom)
    return NodePath(node)


def _make_uvsphere(name, radius, r, g, b, a=1, rings=12, sectors=16):
    """生成 UV 球体"""
    format = GeomVertexFormat.get_v3n3cpt2()
    vdata = GeomVertexData(name, format, Geom.UHStatic)

    pos = GeomVertexWriter(vdata, 'vertex')
    nrm = GeomVertexWriter(vdata, 'normal')
    clr = GeomVertexWriter(vdata, 'color')
    idxs = []

    for i in range(rings + 1):
        theta = math.pi * i / rings
        for j in range(sectors):
            phi = 2 * math.pi * j / sectors
            x = radius * math.sin(theta) * math.cos(phi)
            y = radius * math.sin(theta) * math.sin(phi)
            z = radius * math.cos(theta)
            nx, ny, nz = x / radius, y / radius, z / radius
            pos.add_data3(x, y, z)
            nrm.add_data3(nx, ny, nz)
            clr.add_data4(r, g, b, a)
            idxs.append(j)

    tris = GeomTriangles(Geom.UHStatic)
    for i in range(rings):
        for j in range(sectors):
            a0 = i * sectors + j
            a1 = (i + 1) * sectors + j
            b0 = i * sectors + (j + 1) % sectors
            b1 = (i + 1) * sectors + (j + 1) % sectors
            tris.add_vertices(a0, a1, b1)
            tris.add_vertices(a0, b1, b0)

    geom = Geom(vdata)
    geom.add_primitive(tris)
    node = GeomNode(name)
    node.add_geom(geom)
    return NodePath(node)


def _make_grid(size, half, r, g, b, a=0.3):
    """生成网格线"""
    ls = LineSegs('grid')
    ls.set_color(r, g, b, a)
    step = size / 8
    n = int(half // step)
    for i in range(-n, n + 1):
        x = i * step
        ls.move_to(x, -half, 0.01)
        ls.draw_to(x, half, 0.01)
        ls.move_to(-half, x, 0.01)
        ls.draw_to(half, x, 0.01)
    return NodePath(ls.create())

# ============ 常量 ============
PLAYER_SPEED = 8.0
MONSTER_SPEED = 3.5
ATTACK_RANGE = 3.5
ATTACK_CD = 0.35
SPAWN_INTERVAL = 2.0
MAX_MONSTERS = 10
GROUND_HALF = 16
MAX_HP = 1


class Monster:
    """红色球体小怪"""

    def __init__(self, game, pos):
        self.game = game
        self.hp = 1
        self.base_speed = MONSTER_SPEED + random.uniform(-0.5, 0.5)
        self.np = _make_uvsphere('monster', 0.7, 1, 0.3, 0.2)
        self.np.set_pos(pos)
        self.np.reparent_to(game.render)
        self.hit_timer = 0.0
        self.dead = False

    def update(self, dt):
        if self.dead:
            return
        if self.game.game_over:
            return

        # 速度随击杀数递增（每杀10只 +0.3，上限 3 倍基础速度）
        speed_mult = 1.0 + min(self.game.kill_count * 0.1, 2.0)
        speed = self.base_speed * speed_mult

        # 受击闪烁
        if self.hit_timer > 0:
            self.hit_timer -= dt
            flash = int(self.hit_timer * 20) % 2
            self.np.set_color(Vec4(1, 1, 1, 1) if flash else Vec4(1, 0.3, 0.2, 1))
            if self.hit_timer <= 0:
                self.np.set_color(1, 0.3, 0.2, 1)

        target = self.game.player.np.get_pos()
        pos = self.np.get_pos()
        delta = target - pos
        delta.z = 0
        d = delta.length()
        if d > 0.1:
            self.np.set_pos(pos + (delta / d) * speed * dt)

    def hit(self):
        self.hit_timer = 0.3
        self.hp -= 1

    def destroy(self):
        self.dead = True


class Player:
    """蓝色方块玩家"""

    def __init__(self, game):
        self.game = game
        self.hp = MAX_HP
        self.alive = True
        self.invincible_timer = 0.0
        self.attack_timer = 0.0

        self.np = _make_box('player', 0.9, 0.9, 0.9, 0.2, 0.5, 1)
        self.np.set_pos(0, 0, 0.45)
        self.np.reparent_to(game.render)

        # 移动状态
        self._fwd = self._bwd = self._left = self._right = False
        self.attacking = False
        self.attack_anim_timer = 0.0
        self.original_scale = 0.9

        # 绑定按键（用默认参数捕获当前 attr 值）
        for k, attr in [('w', '_fwd'), ('s', '_bwd'),
                        ('a', '_left'), ('d', '_right')]:
            game.accept(k, lambda a=attr: setattr(self, a, True))
            game.accept(f'{k}-up', lambda a=attr: setattr(self, a, False))

    def update(self, dt):
        if not self.alive:
            return

        # 攻击动画
        if self.attacking:
            self.attack_anim_timer -= dt
            t = self.attack_anim_timer / 0.2
            self.np.set_scale(self.original_scale * (1.0 + 0.3 * t))
            if self.attack_anim_timer <= 0:
                self.attacking = False
                self.np.set_scale(self.original_scale)

        # 相机相对方向
        cf = self.game.camera.get_quat().get_forward()
        cf.z = 0
        if cf.length_squared() > 1e-6:
            cf.normalize()
        cr = Vec3(cf.y, -cf.x, 0)

        move = Vec3(0)
        if self._fwd:
            move += cf
        if self._bwd:
            move -= cf
        if self._left:
            move -= cr
        if self._right:
            move += cr

        if move.length_squared() > 1e-6:
            move.normalize()
            p = self.np.get_pos()
            np = p + move * PLAYER_SPEED * dt
            np.x = max(-GROUND_HALF, min(GROUND_HALF, np.x))
            np.y = max(-GROUND_HALF, min(GROUND_HALF, np.y))
            self.np.set_pos(np)
            self.np.set_h(math.degrees(math.atan2(move.x, move.y)))

        # 冷却计时
        self.invincible_timer = max(0.0, self.invincible_timer - dt)
        self.attack_timer = max(0.0, self.attack_timer - dt)

        # 无敌闪烁效果
        if self.invincible_timer > 0:
            flash = int(self.invincible_timer * 10) % 2
            self.np.set_color(Vec4(1, 1, 1, 1) if flash else Vec4(0.2, 0.5, 1, 1))
        else:
            self.np.set_color(0.2, 0.5, 1, 1)

    def try_attack(self):
        """返回攻击范围内的怪物列表"""
        if self.attack_timer > 0 or not self.alive:
            return []
        self.attack_timer = ATTACK_CD
        self.attacking = True
        self.attack_anim_timer = 0.2

        rad = math.radians(self.np.get_h())
        fwd = Vec3(math.sin(rad), math.cos(rad), 0)
        pos = self.np.get_pos()
        hits = []
        for m in self.game.monsters:
            d = m.np.get_pos() - pos
            d.z = 0
            dist = d.length()
            if dist < ATTACK_RANGE and fwd.dot(d / dist) > 0.4:
                hits.append(m)
        return hits

    def take_damage(self):
        if self.invincible_timer > 0 or not self.alive:
            return False
        self.hp -= 1
        self.invincible_timer = 1.0
        if self.hp <= 0:
            self.hp = 0
            self.alive = False
        return not self.alive


class Game(ShowBase):
    def __init__(self):
        ShowBase.__init__(self)
        self.set_background_color(0.08, 0.08, 0.2, 1)
        self.disableMouse()

        self._make_ground()
        self._make_lights()

        self.cam_offset = Vec3(0, -18, 14)

        self.player = Player(self)
        self.monsters = []
        self.kill_count = 0
        self.game_over = False
        self.spawn_timer = 0.0

        self.accept('j', self._on_attack)
        self._make_hud()

        self.taskMgr.add(self._update, 'update')

    def _make_ground(self):
        cm = CardMaker('ground')
        cm.set_frame(-GROUND_HALF, GROUND_HALF, -GROUND_HALF, GROUND_HALF)
        gnd = NodePath(cm.generate())
        gnd.set_pos(0, 0, 0)
        gnd.set_color(0.15, 0.25, 0.15, 1)
        gnd.reparent_to(self.render)
        grid = _make_grid(GROUND_HALF * 2, GROUND_HALF, 0.3, 0.5, 0.3, 0.25)
        grid.reparent_to(self.render)

    def _make_lights(self):
        al = AmbientLight('amb')
        al.set_color(Vec4(0.3, 0.3, 0.35, 1))
        self.render.set_light(self.render.attach_new_node(al))
        sl = DirectionalLight('sun')
        sl.set_color(Vec4(0.9, 0.9, 1, 1))
        sl.set_direction(Vec3(2, -3, -5))
        self.render.set_light(self.render.attach_new_node(sl))

    def _make_hud(self):
        self.hp_text = OnscreenText(
            text=f"HP: {self.player.hp}/{MAX_HP}",
            pos=(-1.3, 0.92), scale=0.07, fg=(1, 1, 1, 1),
            align=TextNode.A_left, mayChange=True)
        self.kill_text = OnscreenText(
            text="Kills: 0", pos=(1.3, 0.92), scale=0.07,
            fg=(1, 1, 1, 1), align=TextNode.A_right, mayChange=True)
        self.go_text = OnscreenText(
            text="GAME OVER\nPress R to restart", pos=(0, 0), scale=0.1,
            fg=(1, 0.3, 0.3, 1), align=TextNode.A_center)
        self.go_text.hide()
        OnscreenText(
            text="WASD:Move  J:Attack", pos=(0, -0.92), scale=0.05,
            fg=(0.6, 0.6, 0.6, 1), align=TextNode.A_center)

    def _on_attack(self):
        if self.game_over:
            return
        for m in self.player.try_attack():
            m.hit()
            if m.hp <= 0:
                self.monsters.remove(m)
                self.kill_count += 1
                self.kill_text.setText(f"Kills: {self.kill_count}")
                # 死亡缩放消失动画
                m.np.set_scale(0.7 * 2)
                self.taskMgr.doMethodLater(0.15, lambda task, mon=m: self._remove_dead(mon), 'death_fade')
            else:
                # 受击弹开
                self._knockback(m)

    def _knockback(self, m):
        pp = self.player.np.get_pos()
        mp = m.np.get_pos()
        d = mp - pp
        d.z = 0
        d_norm = d.length()
        if d_norm > 0.01:
            m.np.set_pos(mp + d / d_norm * 1.5)

    def _remove_dead(self, m):
        if not m.dead:
            m.destroy()
            m.np.remove_node()

    def _spawn(self):
        if len(self.monsters) >= MAX_MONSTERS:
            return
        pp = self.player.np.get_pos()
        for _ in range(10):
            a = random.uniform(0, math.pi * 2)
            r = random.uniform(GROUND_HALF * 0.5, GROUND_HALF * 0.85)
            x, y = math.cos(a) * r, math.sin(a) * r
            if (x - pp.x) ** 2 + (y - pp.y) ** 2 > 16:
                self.monsters.append(Monster(self, Vec3(x, y, 0.5)))
                return
        x = random.uniform(-GROUND_HALF, GROUND_HALF)
        y = random.uniform(-GROUND_HALF, GROUND_HALF)
        self.monsters.append(Monster(self, Vec3(x, y, 0.5)))

    def _update(self, task):
        dt = globalClock.get_dt()  # type: ignore
        if not self.game_over:
            self.player.update(dt)

            pp = self.player.np.get_pos()
            self.camera.set_pos(pp + self.cam_offset)
            self.camera.look_at(pp)

            for m in list(self.monsters):
                m.update(dt)
                if (m.np.get_pos() - pp).length() < 1.2:
                    if self.player.take_damage():
                        self.game_over = True
                        self.go_text.show()
                        self.accept('r', self._restart)
                    self.hp_text.setText(f"HP: {self.player.hp}/{MAX_HP}")

            self.spawn_timer += dt
            if self.spawn_timer >= SPAWN_INTERVAL:
                self.spawn_timer -= SPAWN_INTERVAL
                self._spawn()
        return Task.cont

    def _restart(self):
        for m in self.monsters:
            m.destroy()
        self.monsters.clear()
        self.player.np.set_pos(0, 0, 0.5)
        self.player.hp = MAX_HP
        self.player.alive = True
        self.player.invincible_timer = 0
        self.player.attack_timer = 0
        self.player.np.set_h(0)
        self.player.np.set_color(0.2, 0.5, 1, 1)
        self.kill_count = 0
        self.game_over = False
        self.spawn_timer = 0
        self.hp_text.setText(f"HP: {MAX_HP}/{MAX_HP}")
        self.kill_text.setText("Kills: 0")
        self.go_text.hide()
        self.ignore('r')


if __name__ == '__main__':
    Game().run()

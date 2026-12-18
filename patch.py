import pathlib, shutil, glob
R = pathlib.Path("upstream"); A = pathlib.Path("SDL/android-project"); J = A/"app/jni"

def sub(f, old, new, n=1):
    p = R/f if isinstance(f, str) else f
    s = p.read_text()
    assert old in s, f"patch gagal: {p}: {old}"
    p.write_text(s.replace(old, new, n))

# GLES 1.1: renderer memakai fixed-function, didukung langsung oleh Android
sub("include/GLPlatform.h", "#ifdef __vita__\n#include <vitaGL.h>\n", """#ifdef __vita__
#include <vitaGL.h>
#elif defined(__ANDROID__)
#define GL_GLEXT_PROTOTYPES
#include <GLES/gl.h>
#include <GLES/glext.h>
#define glGenFramebuffers glGenFramebuffersOES
#define glBindFramebuffer glBindFramebufferOES
#define glFramebufferTexture2D glFramebufferTexture2DOES
#define glCheckFramebufferStatus glCheckFramebufferStatusOES
#define glDeleteFramebuffers glDeleteFramebuffersOES
#define GL_FRAMEBUFFER GL_FRAMEBUFFER_OES
#define GL_COLOR_ATTACHMENT0 GL_COLOR_ATTACHMENT0_OES
#define GL_FRAMEBUFFER_COMPLETE GL_FRAMEBUFFER_COMPLETE_OES
""")
sub("src/render/Renderer.cpp", "#ifndef __vita__", "#if !defined(__vita__) && !defined(__ANDROID__)", 2)

sub("src/main.cpp", "int main(int argc, char* argv[]) {", r"""#ifdef __ANDROID__
#include <unistd.h>
#include <dirent.h>
#include <strings.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
// Folder data valid = punya subfolder "data" dan "Images" (huruf besar/kecil bebas).
static bool HWHasData(const char* dir) {
    DIR* d = opendir(dir);
    if (!d) return false;
    bool hasData = false, hasImages = false;
    while (dirent* e = readdir(d)) {
        if (!strcasecmp(e->d_name, "data")) hasData = true;
        if (!strcasecmp(e->d_name, "Images")) hasImages = true;
    }
    closedir(d);
    return hasData && hasImages;
}
// Cari folder data, pindah ke sana, dan alihkan log ke log.txt di folder itu.
static bool HWSetupStorage() {
    static const char* dirs[] = {
        "/sdcard/HeavyWeapon", "/storage/emulated/0/HeavyWeapon",
        "/sdcard/Download/HeavyWeapon", "/sdcard/Heavy Weapon Deluxe"
    };
    for (;;) {
        for (const char* d : dirs) {
            if (HWHasData(d) && chdir(d) == 0) {
                setenv("HW_DIR", d, 1);
                if (!freopen("log.txt", "w", stderr)) return true;
                fprintf(stderr, "Folder data: %s\n", d);
                return true;
            }
        }
        // Izin file belum diberikan: tunggu. Aplikasi dimulai ulang otomatis setelah izin aktif.
        if (!getenv("HW_NEEDPERM")) break;
        usleep(500000);
    }
    SDL_ShowSimpleMessageBox(SDL_MESSAGEBOX_ERROR, "Heavy Weapon",
        "Data game tidak ditemukan.\n\n"
        "Folder data, Fonts, Images, Music, dan Sounds harus berada langsung di dalam "
        "/sdcard/HeavyWeapon.\n\nPastikan juga akses semua file sudah aktif.", nullptr);
    return false;
}
#endif
int main(int argc, char* argv[]) {
#ifdef __ANDROID__
    if (!HWSetupStorage()) return 1;
    SDL_SetHint(SDL_HINT_ANDROID_TRAP_BACK_BUTTON, "1");
    SDL_SetHint(SDL_HINT_ORIENTATIONS, "LandscapeLeft LandscapeRight");
#endif""")
sub("src/main.cpp", "    SDL_GL_SetAttribute(SDL_GL_DEPTH_SIZE, 0);", """    SDL_GL_SetAttribute(SDL_GL_DEPTH_SIZE, 0);
#ifdef __ANDROID__
    SDL_GL_SetAttribute(SDL_GL_CONTEXT_PROFILE_MASK, SDL_GL_CONTEXT_PROFILE_ES);
    SDL_GL_SetAttribute(SDL_GL_CONTEXT_MAJOR_VERSION, 1);
    SDL_GL_SetAttribute(SDL_GL_CONTEXT_MINOR_VERSION, 1);
#endif""")
sub("src/main.cpp", "SDL_WINDOW_ALLOW_HIGHDPI;", """SDL_WINDOW_ALLOW_HIGHDPI;
#ifdef __ANDROID__
    winFlags |= SDL_WINDOW_FULLSCREEN;
#endif""")
# SDL di Android hanya membuka jalur RELATIF dari aset APK, bukan dari penyimpanan.
# Jadi semua aset harus dicari lewat jalur ABSOLUT (/sdcard/HeavyWeapon/...).
sub("src/platform/Vfs.cpp", '#include "Vfs.h"', '#include "Vfs.h"\n#include <stdlib.h>')
sub("src/platform/Vfs.cpp", '#ifdef __vita__\n    sSearchPaths.push_back("ux0:data/heavyweapon/");', """#ifdef __ANDROID__
    if (const char* hw = getenv("HW_DIR")) sSearchPaths.push_back(std::string(hw) + "/");
#endif
#ifdef __vita__
    sSearchPaths.push_back("ux0:data/heavyweapon/");""")
# Catat versi GL dan ukuran layar ke log.txt
sub("src/main.cpp", "    SDL_GL_SetSwapInterval(1); // VSync enabled", """    SDL_GL_SetSwapInterval(1); // VSync enabled
#ifdef __ANDROID__
    {
        int dw = 0, dh = 0;
        SDL_GL_GetDrawableSize(window, &dw, &dh);
        std::cerr << "GL_VERSION=" << (const char*)glGetString(GL_VERSION)
                  << " GL_RENDERER=" << (const char*)glGetString(GL_RENDERER)
                  << " layar=" << dw << "x" << dh;
        GLint maxTex = 0;
        glGetIntegerv(GL_MAX_TEXTURE_SIZE, &maxTex);
        const char* ext = (const char*)glGetString(GL_EXTENSIONS);
        std::cerr << " maxTex=" << maxTex << " npot=" << ((ext && strstr(ext, "npot")) ? 1 : 0) << std::endl;
    }
#endif""")
# Beri pesan di layar kalau engine gagal start
sub("src/main.cpp", "            exitCode = 1;", """            exitCode = 1;
#ifdef __ANDROID__
            SDL_ShowSimpleMessageBox(SDL_MESSAGEBOX_ERROR, "Heavy Weapon",
                "Game gagal dimulai. Lihat log.txt di folder HeavyWeapon.", nullptr);
#endif""")

f = "src/platform/InputManager.cpp"
sub(f, "            Renderer::DisplayToLogical(event.tfinger.x * DISPLAY_WIDTH, event.tfinger.y * DISPLAY_HEIGHT,",
"""            int tw = DISPLAY_WIDTH, th = DISPLAY_HEIGHT;
#ifdef __ANDROID__
            SDL_GL_GetDrawableSize(SDL_GL_GetCurrentWindow(), &tw, &th);
            {
                float hwx = 0.0f, hwy = 0.0f;
                Renderer::DisplayToLogical(event.tfinger.x * tw, event.tfinger.y * th, hwx, hwy);
                if (HWTouchButton(event, hwx, hwy)) continue;
            }
#endif
            Renderer::DisplayToLogical(event.tfinger.x * tw, event.tfinger.y * th,""")
sub(f, "keys[SDL_SCANCODE_BACKSPACE];", "keys[SDL_SCANCODE_BACKSPACE] || keys[SDL_SCANCODE_AC_BACK];")
sub(f, "keys[SDL_SCANCODE_P];", "keys[SDL_SCANCODE_P] || keys[SDL_SCANCODE_AC_BACK];")

# ===== Layar penuh (stretch), kecuali ada file keep43.txt di folder HeavyWeapon =====
sub("src/main.cpp", "    if (!ParseArgs(argc, argv, opts, windowScale)) {\n        return 1;\n    }\n",
"""    if (!ParseArgs(argc, argv, opts, windowScale)) {
        return 1;
    }
#ifdef __ANDROID__
    opts.stretch = access("keep43.txt", F_OK) != 0;
#endif
""")

# ===== Musik level: file .mo3 tidak bisa diputar, pakai versi .ogg di folder yang sama =====
sub("src/platform/AudioSystem.cpp", 'if (ext == ".mo3") {', 'if (ext == ".mo3" && !Vfs::Exists(path.substr(0, path.size() - 4) + ".ogg") && !(getenv("HW_DIR") && Vfs::Exists(std::string(getenv("HW_DIR")) + "/" + path.substr(0, path.size() - 4) + ".ogg"))) {')
sub("src/platform/AudioSystem.cpp", '    std::string resolved = Vfs::Resolve(path);\n    if (!Vfs::Exists(resolved)) {\n        std::cerr << "[AudioSystem] Music not found',
'''    std::string playPath = path;
    if (playPath.size() >= 4) {
        std::string e = playPath.substr(playPath.size() - 4);
        for (char& c : e) c = (char)std::tolower((unsigned char)c);
        if (e == ".mo3") playPath = playPath.substr(0, playPath.size() - 4) + ".ogg";
    }
    std::string resolved = Vfs::Resolve(playPath);
    if (!Vfs::Exists(resolved)) {
        std::cerr << "[AudioSystem] Music not found''')


# ===== v8: musik tidak ditemukan lewat jalur relatif -> coba jalur absolut folder data =====
sub("src/platform/AudioSystem.cpp", '    std::string resolved = Vfs::Resolve(playPath);\n    if (!Vfs::Exists(resolved)) {',
'''    std::string resolved = Vfs::Resolve(playPath);
#ifdef __ANDROID__
    if (!Vfs::Exists(resolved)) {
        if (const char* hw = getenv("HW_DIR")) {
            std::string alt = std::string(hw) + "/" + playPath;
            if (Vfs::Exists(alt)) resolved = alt;
            else std::cerr << "[AudioSystem] cek juga: " << alt << std::endl;
            if (!Vfs::Exists(resolved)) {
                // Musik level (.mo3) tidak punya versi .ogg: pakai LoveTheme.ogg daripada sunyi.
                std::string lt = std::string(hw) + "/Music/LoveTheme.ogg";
                if (Vfs::Exists(lt)) resolved = lt;
            }
        }
    }
#endif
    if (!Vfs::Exists(resolved)) {''')

# ===== Tombol layar: NUKE, LASER, PAUSE =====
(R/"include/TouchButtons.h").write_text(r"""#pragma once
#include "Renderer.h"
#include "FontRenderer.h"
#include <cmath>

namespace HeavyWeapon {

struct TouchBtn { float x, y, w, h; const char* label; };

// Koordinat logis 640x480.
inline const TouchBtn* TouchBtns(int& n) {
    static const TouchBtn b[] = {
        { 536.0f,  36.0f, 42.0f, 28.0f, "NUKE" },
        { 592.0f,  36.0f, 42.0f, 28.0f, "II" },
    };
    n = 2;
    return b;
}

inline bool gTouchButtonsOn = false;

inline int TouchBtnAt(float x, float y) {
    int n = 0;
    const TouchBtn* b = TouchBtns(n);
    for (int i = 0; i < n; ++i) {
        if (x >= b[i].x - 6 && x <= b[i].x + b[i].w + 6 && y >= b[i].y - 6 && y <= b[i].y + b[i].h + 6) return i;
    }
    return -1;
}

// Ikon nuke (simbol radiasi): lingkaran kuning dengan tiga bilah hitam, digambar per baris piksel.
inline void DrawNukeIcon(float cx, float cy) {
    const int R = 12;
    for (int y = -R; y <= R; ++y) {
        int start = -R, kind = 0;                       // 0 = kosong, 1 = kuning, 2 = hitam
        for (int x = -R; x <= R + 1; ++x) {
            int k = 0;
            const float d = std::sqrt((float)(x * x + y * y));
            if (x <= R && d <= R + 0.3f) {
                float a = std::atan2((float)-y, (float)x) * 57.29578f + 360.0f;
                const bool blade = std::fmod(a - 60.0f, 120.0f) < 60.0f;   // bilah di atas, kiri bawah, kanan bawah
                k = (d <= 2.5f || (blade && d >= 4.5f && d <= 10.0f)) ? 2 : 1;
            }
            if (k != kind) {
                if (kind == 1) Renderer::DrawFillRect(cx + start, cy + y, (float)(x - start), 1.0f, { 1.0f, 0.82f, 0.05f, 1.0f });
                if (kind == 2) Renderer::DrawFillRect(cx + start, cy + y, (float)(x - start), 1.0f, { 0.05f, 0.05f, 0.05f, 1.0f });
                start = x; kind = k;
            }
        }
    }
}

inline void DrawTouchButtons() {
    int n = 0;
    const TouchBtn* b = TouchBtns(n);
    for (int i = 0; i < n; ++i) {
        Renderer::DrawFillRect(b[i].x, b[i].y, b[i].w, b[i].h, { 0.0f, 0.0f, 0.0f, 0.45f });
        Renderer::DrawRect(b[i].x, b[i].y, b[i].w, b[i].h, { 1.0f, 1.0f, 1.0f, 0.85f });
        if (i == 0) { DrawNukeIcon(b[i].x + b[i].w * 0.5f, b[i].y + b[i].h * 0.5f); continue; }
        FontRenderer::DrawString("Normal", b[i].label, b[i].x + b[i].w * 0.5f, b[i].y + b[i].h * 0.5f - 8.0f,
                                 { 1.0f, 1.0f, 1.0f, 0.95f }, 1.0f, ALIGN_CENTER);
    }
    Renderer::SetColor(Color4f::White());
}

} // namespace HeavyWeapon
""")

f = "src/platform/InputManager.cpp"
sub(f, '#include "InputManager.h"', '#include "InputManager.h"\n#include "TouchButtons.h"')
sub(f, "void InputManager::Update() {", r"""static bool sHWNukePulse = false, sHWLaserPulse = false, sHWPausePulse = false;
#ifdef __ANDROID__
static SDL_FingerID sHWBtnFingers[4];
static int sHWNumBtn = 0;
// true = jari ini milik tombol layar dan tidak boleh dipakai untuk mengarahkan tank.
static bool HWTouchButton(const SDL_Event& e, float x, float y) {
    for (int i = 0; i < sHWNumBtn; ++i)
        if (sHWBtnFingers[i] == e.tfinger.fingerId) return true;
    if (e.type != SDL_FINGERDOWN || !gTouchButtonsOn || sHWNumBtn >= 4) return false;
    int b = TouchBtnAt(x, y);
    if (b < 0) return false;
    sHWBtnFingers[sHWNumBtn++] = e.tfinger.fingerId;
    if (b == 0) sHWNukePulse = true;
    else sHWPausePulse = true;
    return true;
}
static bool HWButtonFingerUp(SDL_FingerID id) {
    for (int i = 0; i < sHWNumBtn; ++i) {
        if (sHWBtnFingers[i] == id) { sHWBtnFingers[i] = sHWBtnFingers[--sHWNumBtn]; return true; }
    }
    return false;
}
#endif
void InputManager::Update() {""")
sub(f, "        } else if (event.type == SDL_FINGERUP) {\n            if (!IsFrontTouch(event.tfinger.touchId)) continue;",
"""        } else if (event.type == SDL_FINGERUP) {
#ifdef __ANDROID__
            if (HWButtonFingerUp(event.tfinger.fingerId)) continue;
#endif
            if (!IsFrontTouch(event.tfinger.touchId)) continue;""")
sub(f, "keys[SDL_SCANCODE_X] || keys[SDL_SCANCODE_N] || sMouseRightPulse;", "keys[SDL_SCANCODE_X] || keys[SDL_SCANCODE_N] || sMouseRightPulse || sHWNukePulse;")
sub(f, "keys[SDL_SCANCODE_C] || keys[SDL_SCANCODE_M];", "keys[SDL_SCANCODE_C] || keys[SDL_SCANCODE_M] || sHWLaserPulse;")
sub(f, "keys[SDL_SCANCODE_P] || keys[SDL_SCANCODE_AC_BACK];", "keys[SDL_SCANCODE_P] || keys[SDL_SCANCODE_AC_BACK] || sHWPausePulse;")
sub(f, "    sMouseRightPulse = false;\n\n    // A gamepad", "    sMouseRightPulse = false;\n    sHWNukePulse = sHWLaserPulse = sHWPausePulse = false;\n\n    // A gamepad")

g = "src/core/GameEngine.cpp"
sub(g, '#include "InputManager.h"', '#include "InputManager.h"\n#include "TouchButtons.h"')
sub(g, "    Renderer::BeginFrame();\n\n    switch (mState) {", "    Renderer::BeginFrame();\n    gTouchButtonsOn = false;\n\n    switch (mState) {")
sub(g, "void GameEngine::RenderPlaying() {\n    if (mBoard) mBoard->Draw();\n}", """void GameEngine::RenderPlaying() {
    if (mBoard) mBoard->Draw();
#ifdef __ANDROID__
    if (mState == STATE_PLAYING) {
        gTouchButtonsOn = true;
        DrawTouchButtons();
    }
#endif
}""")

# ===== Tekstur lebar (>1024 px): simpan bertumpuk ke bawah supaya koordinat UV tetap kecil =====
sub("include/TextureManager.h", "    bool hasAlpha = false;", "    bool hasAlpha = false;\n    int atlasChunk = 0, atlasRows = 1, atlasW = 0, atlasH = 0;   // lembar lebar disimpan bertumpuk")
t = "src/render/TextureManager.cpp"
sub(t, "    // Apply alpha mask if present\n", "    bool maskOk = false;\n    // Apply alpha mask if present\n")
sub(t, "                SDL_FreeSurface(maskRgba);\n                tex.hasAlpha = true;", "                SDL_FreeSurface(maskRgba);\n                tex.hasAlpha = true;\n                maskOk = true;")
sub(t, "    glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA, tex.width, tex.height, 0, GL_RGBA, GL_UNSIGNED_BYTE, rgbaSurface->pixels);", r"""#if defined(__ANDROID__) || defined(HW_ATLAS)
    if (tex.width > 1024) {
        const int chunk = 1000, rowW = chunk + 2;   // 1 piksel tepi di kiri dan kanan agar filter mulus
        const int rowsN = (tex.width + chunk - 1) / chunk;
        const int pitch = rgbaSurface->pitch / 4;
        const uint32_t* srcPx = static_cast<const uint32_t*>(rgbaSurface->pixels);
        std::vector<uint32_t> atlas((size_t)rowW * tex.height * rowsN);
        for (int r = 0; r < rowsN; ++r)
            for (int y = 0; y < tex.height; ++y)
                for (int x = 0; x < rowW; ++x) {
                    int sx = r * chunk - 1 + x;
                    if (sx < 0) sx = 0;
                    if (sx >= tex.width) sx = tex.width - 1;
                    atlas[((size_t)r * tex.height + y) * rowW + x] = srcPx[(size_t)y * pitch + sx];
                }
        tex.atlasChunk = chunk; tex.atlasRows = rowsN; tex.atlasW = rowW; tex.atlasH = tex.height * rowsN;
        glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA, rowW, tex.atlasH, 0, GL_RGBA, GL_UNSIGNED_BYTE, atlas.data());
        std::cerr << "[tex] lebar " << colorPath << " " << tex.width << "x" << tex.height
                  << " mask=" << (maskOk ? 1 : 0) << " glError=" << glGetError() << std::endl;
    } else
#endif
    glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA, tex.width, tex.height, 0, GL_RGBA, GL_UNSIGNED_BYTE, rgbaSurface->pixels);""")
r_ = "src/render/Renderer.cpp"
sub(r_, "void Renderer::DrawTexture(const Texture* tex, const Rect& dst, const Rect& src) {", r"""#if defined(__ANDROID__) || defined(HW_ATLAS)
static void DrawQuadUV(float x, float y, float w, float h, float u0, float v0, float u1, float v1) {
    GLfloat vertices[] = { x, y, x + w, y, x, y + h, x + w, y + h };
    GLfloat texCoords[] = { u0, v0, u1, v0, u0, v1, u1, v1 };
    glEnableClientState(GL_VERTEX_ARRAY);
    glEnableClientState(GL_TEXTURE_COORD_ARRAY);
    glVertexPointer(2, GL_FLOAT, 0, vertices);
    glTexCoordPointer(2, GL_FLOAT, 0, texCoords);
    glDrawArrays(GL_TRIANGLE_STRIP, 0, 4);
    glDisableClientState(GL_VERTEX_ARRAY);
    glDisableClientState(GL_TEXTURE_COORD_ARRAY);
}
// Menggambar bagian dari lembar lebar yang disimpan bertumpuk (lihat TextureManager).
static void DrawAtlasTexture(const Texture* tex, const Rect& dst, const Rect& src) {
    const bool mirror = src.w < 0.0f;
    const float xa = mirror ? src.x + src.w : src.x;
    const float xb = mirror ? src.x : src.x + src.w;
    const float span = xb - xa;
    if (span <= 0.0f) return;
    const int chunk = tex->atlasChunk;
    const float aw = (float)tex->atlasW, ah = (float)tex->atlasH;
    float a = xa;
    while (a < xb) {
        int r = (int)std::floor(a / (float)chunk);
        if (r < 0) r = 0;
        if (r >= tex->atlasRows) r = tex->atlasRows - 1;
        float rowEnd = (r == tex->atlasRows - 1) ? xb : (float)(r + 1) * chunk;
        float b = std::min(xb, rowEnd);
        if (b <= a) break;
        float ua = (a - (float)r * chunk + 1.0f) / aw;
        float ub = (b - (float)r * chunk + 1.0f) / aw;
        float v0 = ((float)r * tex->height + src.y) / ah;
        float v1 = ((float)r * tex->height + src.y + src.h) / ah;
        if (!mirror) {
            float f0 = (a - xa) / span, f1 = (b - xa) / span;
            DrawQuadUV(dst.x + f0 * dst.w, dst.y, (f1 - f0) * dst.w, dst.h, ua, v0, ub, v1);
        } else {
            float g0 = (xb - b) / span, g1 = (xb - a) / span;
            DrawQuadUV(dst.x + g0 * dst.w, dst.y, (g1 - g0) * dst.w, dst.h, ub, v0, ua, v1);
        }
        a = b;
    }
}
#endif

void Renderer::DrawTexture(const Texture* tex, const Rect& dst, const Rect& src) {""")
sub(r_, "    glBindTexture(GL_TEXTURE_2D, tex->id);\n\n    float u0 = src.x / (float)tex->width;", """    glBindTexture(GL_TEXTURE_2D, tex->id);
#if defined(__ANDROID__) || defined(HW_ATLAS)
    if (tex->atlasChunk > 0) { DrawAtlasTexture(tex, dst, src); return; }
#endif

    float u0 = src.x / (float)tex->width;""")



# ===== v9: tembak otomatis + auto-aim, geser jari = gerak tank, menu pause sentuh =====
sub("src/core/GameEngine.cpp", '#include "game/Bosses.h"', '#include "game/Bosses.h"\n#include "game/Enemies.h"')
sub("src/core/GameEngine.cpp", "    board.SetFiring(input.fireCannon || input.touchDown || mOpts.autoFire);", """#ifdef __ANDROID__
    {
        // Auto-aim: bidik musuh terdekat di layar. Jari hanya menggeser tank kiri-kanan.
        const double tx0 = board.TankX(), ty0 = (double)board.TankY() - 12.0;
        Craft* best = nullptr; double bd = 1e18;
        for (auto& c : board.Crafts()) {
            if (!c || c->dead || c->friendly || !c->hittable) continue;
            if (c->x < -320.0 || c->x > 320.0 || c->y < 40.0 || c->y > 480.0) continue;   // termasuk musuh darat
            double d = std::hypot(c->x - tx0, c->y - ty0);
            if (d < bd) { bd = d; best = c.get(); }
        }
        int tx = best ? (int)best->x + 320 : (int)tx0 + 320;
        int ty = best ? (int)std::min(best->y, ty0 - 4.0) : (int)ty0 - 200;   // musuh darat: bidik mendatar
        float axis = 0.0f;
        if (tx0 < -285.0) {
            axis = 1.0f;   // tank masih di luar layar: biarkan masuk dulu
        } else if (input.fingerDown) {
            axis = (input.touchX - (float)(320.0 + tx0)) / 40.0f;
            axis = std::max(-1.0f, std::min(1.0f, axis));
        }
        board.SetTarget(tx, ty);
        board.SetDriveOverride(true, axis);
        board.SetFiring(true);
    }
#else
    board.SetFiring(input.fireCannon || input.touchDown || mOpts.autoFire);
#endif""")

sub("src/core/GameEngine.cpp", "    (void)dt;\n    const InputState& input = InputManager::GetState();\n    if (input.musicTogglePressed ||", r"""    (void)dt;
    const InputState& input = InputManager::GetState();
#ifdef __ANDROID__
    // Menu jeda: LANJUT / MUSIK / KONTROL (otomatis <-> manual) / KE MENU UTAMA.
    if (input.pausePressed || input.confirmPressed) { mState = STATE_PLAYING; return; }
    if (input.touchPressed) {
        if (InRect(input.touchX, input.touchY, 140.0f, 110.0f, 360.0f, 52.0f)) { mState = STATE_PLAYING; return; }
        if (InRect(input.touchX, input.touchY, 140.0f, 176.0f, 360.0f, 52.0f)) { ToggleMusic(); return; }
        if (InRect(input.touchX, input.touchY, 140.0f, 242.0f, 360.0f, 52.0f)) {
            gManualAim = !gManualAim;
            SaveSettings(AudioSystem::IsMusicEnabled(), mBestSurvival);
            AudioSystem::PlaySound("buttondown", 0.5f);
            return;
        }
        if (InRect(input.touchX, input.touchY, 140.0f, 308.0f, 360.0f, 52.0f)) {
            mState = STATE_TITLE;
            AudioSystem::PlayMusic("Music/LoveTheme.ogg");
            return;
        }
    }
    return;
#endif
    if (input.musicTogglePressed ||""")

sub("src/core/GameEngine.cpp", "void GameEngine::RenderPaused() {\n", r"""void GameEngine::RenderPaused() {
#ifdef __ANDROID__
    Renderer::DrawFillRect(0.0f, 0.0f, (float)SCREEN_WIDTH, (float)SCREEN_HEIGHT, { 0.0f, 0.0f, 0.0f, 1.0f });
    FontRenderer::DrawString("RubberStampLET42", "JEDA", SCREEN_WIDTH * 0.5f, 36.0f, { 1.0f, 1.0f, 1.0f, 1.0f }, 1.0f, ALIGN_CENTER);
    const std::string labels[4] = { "LANJUT", MusicLabel(), gManualAim ? "KONTROL: MANUAL" : "KONTROL: OTOMATIS", "SIMPAN & KE MENU" };
    const float ys[4] = { 110.0f, 176.0f, 242.0f, 308.0f };
    for (int i = 0; i < 4; ++i) {
        Renderer::DrawFillRect(140.0f, ys[i], 360.0f, 52.0f, { 0.15f, 0.12f, 0.02f, 0.85f });
        Renderer::DrawRect(140.0f, ys[i], 360.0f, 52.0f, { 1.0f, 0.8f, 0.2f, 0.95f });
        FontRenderer::DrawString("RubberStampLET20", labels[i], SCREEN_WIDTH * 0.5f, ys[i] + 9.0f, { 1.0f, 1.0f, 1.0f, 1.0f }, 1.0f, ALIGN_CENTER);
    }
    FontRenderer::DrawString("Normal", gManualAim ? "MANUAL: TAHAN LAYAR UNTUK GERAK DAN TEMBAK" : "OTOMATIS: GESER JARI, TANK MENEMBAK SENDIRI",
                             SCREEN_WIDTH * 0.5f, 376.0f, { 0.7f, 0.7f, 0.7f, 1.0f }, 0.8f, ALIGN_CENTER);
    return;
#endif
""")


# ===== v12: Vfs::Exists membuang "/" di depan jalur, jadi jalur absolut (/sdcard/...) dianggap tidak ada.
# Akibatnya musik dan efek suara tidak pernah dimuat. Perbaiki di sumbernya + volume musik maksimum.
sub("src/platform/Vfs.cpp", "bool Vfs::Exists(const std::string& relativePath) {\n    bool found;", "bool Vfs::Exists(const std::string& relativePath) {\n    if (!relativePath.empty() && relativePath[0] == '/' && access(relativePath.c_str(), F_OK) == 0) return true;\n    bool found;")
sub("src/platform/AudioSystem.cpp", "int AudioSystem::sMusicVolume = 100;", "int AudioSystem::sMusicVolume = 128;")


# ===== v13: deteksi jari di Android lebih tahan banting + log sentuhan =====
f = "src/platform/InputManager.cpp"
sub(f, '#include "TouchButtons.h"', '#include "TouchButtons.h"\n#include <cstdio>')
sub(f, "        SDL_TouchID front = FrontTouchDevice(found);\n        if (found && SDL_GetNumTouchFingers(front) == 0) sNumFingers = 0;",
"""#ifdef __ANDROID__
        // Jumlahkan jari dari SEMUA perangkat sentuh (HP bisa punya beberapa), bukan satu saja.
        (void)found;
        int hwTotal = 0;
        for (int ti = 0; ti < SDL_GetNumTouchDevices(); ++ti) hwTotal += SDL_GetNumTouchFingers(SDL_GetTouchDevice(ti));
        if (hwTotal == 0) sNumFingers = 0;
#else
        SDL_TouchID front = FrontTouchDevice(found);
        if (found && SDL_GetNumTouchFingers(front) == 0) sNumFingers = 0;
#endif""")
sub(f, "            if (!IsFrontTouch(event.tfinger.touchId)) continue;\n            sLastFingerEventMs = SDL_GetTicks();\n            // Finger coordinates",
"""#ifdef __ANDROID__
            if (event.type == SDL_FINGERDOWN) {
                static int hwLog = 0;
                if (hwLog++ < 15) fprintf(stderr, "[touch] down finger=%lld touch=%lld type=%d front=%d x=%.2f y=%.2f\\n",
                    (long long)event.tfinger.fingerId, (long long)event.tfinger.touchId,
                    (int)SDL_GetTouchDeviceType(event.tfinger.touchId), (int)IsFrontTouch(event.tfinger.touchId),
                    event.tfinger.x, event.tfinger.y);
            }
#endif
            if (!IsFrontTouch(event.tfinger.touchId)) continue;
            sLastFingerEventMs = SDL_GetTicks();
            // Finger coordinates""")
sub("src/core/GameEngine.cpp", "        board.SetTarget(tx, ty);\n        board.SetDriveOverride(true, axis);\n        board.SetFiring(true);",
"""        {
            static int hwTick = 0;
            if (input.touchDown && (++hwTick % 100) == 0)
                fprintf(stderr, "[gerak] finger=%d touchX=%.1f tank=%.1f axis=%.2f\\n", (int)input.fingerDown, input.touchX, 320.0 + tx0, axis);
        }
        board.SetTarget(tx, ty);
        board.SetDriveOverride(true, axis);
        board.SetFiring(true);""")


# ===== v14: teks Indonesia, kredit, pause bersih, animasi peta misi =====
G = "src/core/GameEngine.cpp"

# Teks umum
sub(G, 'IsMusicEnabled() ? "MUSIC: ON" : "MUSIC: OFF"', 'IsMusicEnabled() ? "MUSIK: HIDUP" : "MUSIK: MATI"')
sub(G, 'const std::string rows[2] = { MusicLabel(), "BACK" };', 'const std::string rows[3] = { MusicLabel(), gManualAim ? "KONTROL: MANUAL" : "KONTROL: OTOMATIS", "KEMBALI" };')
sub(G, 'const char* hint = "ENTER/CLICK: CHANGE    ESC: BACK";', 'const char* hint = "KETUK: UBAH    TOMBOL BACK: KEMBALI";')
sub(G, '"SURVIVAL OVER"', '"BERTAHAN SELESAI"')
sub(G, '"TIME SURVIVED: %d:%02d"', '"WAKTU BERTAHAN: %d:%02d"')
sub(G, '"NEW BEST TIME!"', '"REKOR BARU!"')
sub(G, '"BEST: %d:%02d"', '"TERBAIK: %d:%02d"')
sub(G, '"MISSION FAILED"', '"MISI GAGAL"')
sub(G, '"FINAL SCORE: "', '"SKOR AKHIR: "')
sub(G, '"PRESS CROSS TO RETURN TO HEADQUARTERS"', '"KETUK UNTUK KEMBALI KE MARKAS"')

# Layar KONTROL: kontrol Android dalam bahasa Indonesia + kredit port
sub(G, "void GameEngine::RenderHelp() {\n", r"""void GameEngine::RenderHelp() {
#ifdef __ANDROID__
    {
    DrawMenuPanelBackdrop("KONTROL");
    struct HRow { const char* keys; const char* what; };
    static const HRow kTouch[] = {
        { "MODE OTOMATIS",  "GESER: GERAK, AUTO TEMBAK" },
        { "MODE MANUAL",    "TAHAN: GERAK + TEMBAK" },
        { "TOMBOL NUKE",    "LEDAKKAN NUKE" },
        { "TOMBOL II/BACK", "JEDA PERMAINAN" },
    };
    static const HRow kPadId[] = {
        { "STIK KIRI/D-PAD", "GERAK" },
        { "STIK KANAN",      "BIDIK (DORONG = TEMBAK)" },
        { "A / R",           "TEMBAK" },
        { "Y / L",           "NUKE" },
        { "START",           "JEDA" },
        { "SELECT",          "MUSIK HIDUP / MATI" },
    };
    const float lineH = 20.0f, colKeys = 40.0f, colWhat = 270.0f;
    float y = 88.0f;
    auto section = [&](const char* name) {
        FontRenderer::DrawString("Normal", name, colKeys, y, { 1.0f, 0.85f, 0.2f, 1.0f });
        y += lineH;
    };
    auto row = [&](const HRow& r) {
        FontRenderer::DrawString("Normal", r.keys, colKeys + 10.0f, y, { 0.3f, 1.0f, 0.3f, 1.0f });
        FontRenderer::DrawString("Normal", r.what, colWhat, y, Color4f::White());
        y += lineH;
    };
    section("LAYAR SENTUH (MODE: MENU JEDA/OPSI)");
    for (const HRow& r : kTouch) row(r);
    y += 6.0f;
    section("GAMEPAD (OPSIONAL)");
    for (const HRow& r : kPadId) row(r);
    Renderer::DrawFillRect(60.0f, 386.0f, 520.0f, 1.0f, { 1.0f, 0.85f, 0.2f, 0.5f });
    FontRenderer::DrawString("Normal", "Port Android By : Fiq Studio", SCREEN_WIDTH * 0.5f, 392.0f, { 1.0f, 0.85f, 0.2f, 1.0f }, 1.0f, ALIGN_CENTER);
    FontRenderer::DrawString("Normal", "IG : @fiqq_god", SCREEN_WIDTH * 0.5f, 414.0f, { 0.3f, 1.0f, 0.3f, 1.0f }, 1.0f, ALIGN_CENTER);
    FontRenderer::DrawString("Normal", "KETUK LAYAR UNTUK KEMBALI", SCREEN_WIDTH * 0.5f, 450.0f, { 0.6f, 0.6f, 0.6f, 1.0f }, 1.0f, ALIGN_CENTER);
    return;
    }
#endif
""")

# ===== v15: layar peta misi: peta di-zoom ke wilayah, lalu muncul briefing + daftar musuh =====
sub(G, "void GameEngine::UpdateMissionSelect(float dt) {\n    (void)dt;\n    const InputState& input = InputManager::GetState();\n", r"""#ifdef __ANDROID__
static uint32_t gMsT0 = 0, gMsLast = 0;
static int gMsIdx = -1;
static float HWSmooth(float x) { x = x < 0.0f ? 0.0f : (x > 1.0f ? 1.0f : x); return x * x * (3.0f - 2.0f * x); }
// Teks dengan pemotongan baris otomatis (baris baru dihormati). Mengembalikan y setelah baris terakhir.
static float HWWrap(const char* font, const std::string& text, float x, float y, float maxW, float sc, const Color4f& col, float maxY) {
    const float lineH = FontRenderer::GetStringHeight(font, sc) + 1.0f;
    std::istringstream paras(text);
    std::string para;
    while (std::getline(paras, para)) {
        if (!para.empty() && para.back() == '\r') para.pop_back();
        if (para.empty()) { y += 6.0f; continue; }
        std::istringstream words(para);
        std::string word, line;
        while (words >> word) {
            std::string cand = line.empty() ? word : line + " " + word;
            if (!line.empty() && FontRenderer::GetStringWidth(font, cand, sc) > maxW) {
                if (y < maxY) FontRenderer::DrawString(font, line, x, y, col, sc);
                y += lineH;
                line = word;
            } else {
                line = cand;
            }
        }
        if (!line.empty()) {
            if (y < maxY) FontRenderer::DrawString(font, line, x, y, col, sc);
            y += lineH;
        }
    }
    return y;
}
// Outline wilayah misi: tepi bentuk wilayah (dari alpha missionN.png) digambar sebagai garis tipis
// dengan cahaya yang berputar halus mengelilingi wilayah. Dihitung di CPU, diunggah tiap frame.
struct HWRing {
    int terr = -1, w = 0, h = 0;
    bool ok = false;
    std::vector<int> idx;        // offset piksel tepi
    std::vector<float> ang;      // sudut piksel terhadap pusat wilayah
    std::vector<float> fac;      // kekuatan tepi 0..1 (halus di pinggir garis)
    std::vector<uint8_t> buf;
    Texture tex;
};
static HWRing gHWRing;
static void HWBuildRing(int terr) {
    HWRing& R = gHWRing;
    R.terr = terr; R.ok = false;
    R.idx.clear(); R.ang.clear(); R.fac.clear();
    SDL_Surface* raw = IMG_Load(Vfs::Resolve("Images/mission" + std::to_string(terr + 1) + ".png").c_str());
    if (!raw) return;
    SDL_Surface* sf = SDL_ConvertSurfaceFormat(raw, SDL_PIXELFORMAT_RGBA32, 0);
    SDL_FreeSurface(raw);
    if (!sf) return;
    const int w = sf->w, h = sf->h;
    std::vector<uint8_t> a((size_t)w * h);
    for (int y = 0; y < h; ++y) {
        const uint8_t* row = (const uint8_t*)sf->pixels + (size_t)y * sf->pitch;
        for (int x = 0; x < w; ++x) a[(size_t)y * w + x] = row[x * 4 + 3];
    }
    SDL_FreeSurface(sf);
    std::vector<int> px, py;
    const int RAD = 3;
    for (int y = 0; y < h; ++y) {
        for (int x = 0; x < w; ++x) {
            if (a[(size_t)y * w + x] < 128) continue;
            float dmin = 99.0f;
            for (int dy = -RAD; dy <= RAD; ++dy) {
                for (int dx = -RAD; dx <= RAD; ++dx) {
                    const int nx = x + dx, ny = y + dy;
                    const bool outside = nx < 0 || ny < 0 || nx >= w || ny >= h || a[(size_t)ny * w + nx] < 128;
                    if (outside) dmin = std::min(dmin, std::sqrt((float)(dx * dx + dy * dy)));
                }
            }
            if (dmin > 2.8f) continue;
            R.idx.push_back(y * w + x);
            R.fac.push_back(std::max(0.0f, std::min(1.0f, (2.8f - dmin) / 1.8f)));
            px.push_back(x); py.push_back(y);
        }
    }
    if (px.empty()) return;
    double sx = 0.0, sy = 0.0;
    for (size_t k = 0; k < px.size(); ++k) { sx += px[k]; sy += py[k]; }
    sx /= (double)px.size(); sy /= (double)px.size();
    for (size_t k = 0; k < px.size(); ++k) R.ang.push_back((float)std::atan2((double)py[k] - sy, (double)px[k] - sx));
    if (R.tex.id) { glDeleteTextures(1, &R.tex.id); R.tex.id = 0; }
    glGenTextures(1, &R.tex.id);
    glBindTexture(GL_TEXTURE_2D, R.tex.id);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
    R.buf.assign((size_t)w * h * 4, 0);
    glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA, w, h, 0, GL_RGBA, GL_UNSIGNED_BYTE, R.buf.data());
    R.w = w; R.h = h;
    R.tex.width = w; R.tex.height = h; R.tex.cols = 1; R.tex.rows = 1; R.tex.hasAlpha = true;
    R.ok = true;
}
static void HWUpdateRing(float t) {
    HWRing& R = gHWRing;
    const float phase = t * 2.2f;
    for (size_t k = 0; k < R.idx.size(); ++k) {
        const float wv = 0.5f + 0.5f * std::cos(R.ang[k] - phase);   // cahaya berjalan
        const float w2 = wv * wv, w4 = w2 * w2;
        uint8_t* p = &R.buf[(size_t)R.idx[k] * 4];
        p[0] = 255;
        p[1] = (uint8_t)(150.0f + 105.0f * w2);
        p[2] = (uint8_t)(30.0f + 190.0f * w4);
        p[3] = (uint8_t)(255.0f * R.fac[k] * (0.55f + 0.45f * w2));
    }
    glBindTexture(GL_TEXTURE_2D, R.tex.id);
    glTexSubImage2D(GL_TEXTURE_2D, 0, 0, 0, R.w, R.h, GL_RGBA, GL_UNSIGNED_BYTE, R.buf.data());
}
#endif
void GameEngine::UpdateMissionSelect(float dt) {
    (void)dt;
    const InputState& input = InputManager::GetState();
#ifdef __ANDROID__
    {
        const uint32_t now = SDL_GetTicks();
        if (gMsIdx != mCurrentLevelIndex || now - gMsLast > 250) {
            gMsIdx = mCurrentLevelIndex;
            gMsT0 = now;
            AudioSystem::PlaySound("mapover", 0.6f);
        }
        gMsLast = now;
        // Ketukan pertama saat animasi berjalan = lewati animasi, bukan mulai misi.
        if (input.touchPressed && now - gMsT0 < 2200) { gMsT0 = now - 2200; return; }
    }
    // Setelah kampanye tamat: panah kiri/kanan memilih misi yang ingin dimainkan ulang.
    if (gHWDone && input.touchPressed && input.touchY >= 200.0f && input.touchY <= 280.0f) {
        int d = 0;
        if (input.touchX <= 64.0f) d = -1;
        else if (input.touchX >= 576.0f) d = 1;
        if (d != 0) {
            mCurrentLevelIndex = (mCurrentLevelIndex + d + NUM_CAMPAIGN_MISSIONS) % NUM_CAMPAIGN_MISSIONS;
            HW_SAVE_AT(mCurrentLevelIndex);
            AudioSystem::PlaySound("buttondown", 0.5f);
            return;
        }
    }
#endif
""")

sub(G, "void GameEngine::RenderMissionSelect() {\n", r"""void GameEngine::RenderMissionSelect() {
#ifdef __ANDROID__
    {
    // x, y pojok kiri atas gambar wilayah (missionN.png), lalu titik tengah di dalam wilayah.
    static const int kTerr[10][4] = {
        {  13,  20, 131,  75 }, {   7, 207,  80, 280 }, { 121, 143, 189, 209 }, { 114, 234, 203, 336 },
        { 254, 113, 329, 164 }, { 246,  34, 390,  87 }, { 439,  75, 516, 154 }, { 306, 192, 403, 280 },
        { 396, 248, 532, 328 }, { 251, 349, 301, 418 },
    };
    const int idx = std::max(mCurrentLevelIndex, 0);
    const int terr = idx < 9 ? idx : (idx < 18 ? idx - 9 : 9);      // misi 10-18 mengulang wilayah 1-9
    const float t = (float)(SDL_GetTicks() - gMsT0) * 0.001f;
    const float pulse = 0.5f + 0.5f * std::sin(t * 4.0f);

    // Zoom: 0.5 s diam, lalu 1.5 s mendekat ke wilayah misi.
    const float k = HWSmooth((t - 0.5f) / 1.5f);
    const float z = 1.0f + 1.5f * k;
    const bool panelTop = kTerr[terr][3] > 250;
    const float panelX = 20.0f, panelW = 600.0f, panelH = 210.0f;
    const float panelY = panelTop ? 10.0f : 260.0f;
    const float focusY = panelTop ? 345.0f : 150.0f;                // posisi wilayah di layar setelah zoom
    const float cx = (float)kTerr[terr][2], cy = (float)kTerr[terr][3];
    const float ox = std::max(0.0f, std::min(cx - 320.0f / z, 640.0f - 640.0f / z));
    const float oy = std::max(0.0f, std::min(cy - focusY / z, 480.0f - 480.0f / z));

    if (Texture* mapTex = TextureManager::Get("map")) {
        const float kx = (float)mapTex->width / 640.0f, ky = (float)mapTex->height / 480.0f;
        Renderer::DrawTexture(mapTex, Rect{ 0.0f, 0.0f, 640.0f, 480.0f },
                              Rect{ ox * kx, oy * ky, 640.0f / z * kx, 480.0f / z * ky });
    }
    for (int j = 0; j < 10; ++j) {
        const bool isCur = (j == terr);
        const bool done = (idx >= 9) ? !isCur : (j < terr);
        if (!isCur && !done) continue;
        Texture* tt = TextureManager::Get("mission" + std::to_string(j + 1));
        if (!tt) continue;
        Renderer::SetColor(isCur ? Color4f{ 1.0f, 0.15f, 0.1f, 0.12f + 0.10f * pulse } : Color4f{ 0.1f, 0.9f, 0.2f, 0.22f });
        Renderer::DrawTexture(tt, Rect{ ((float)kTerr[j][0] - ox) * z, ((float)kTerr[j][1] - oy) * z, (float)tt->width * z, (float)tt->height * z },
                              Rect{ 0.0f, 0.0f, (float)tt->width, (float)tt->height });
    }
    Renderer::SetColor(Color4f::White());
    {
        const float sx = (cx - ox) * z, sy = (cy - oy) * z;
        if (gHWRing.terr != terr) HWBuildRing(terr);
        if (gHWRing.ok) {
            HWUpdateRing(t);
            Renderer::SetColor(Color4f::White());
            Renderer::DrawTexture(&gHWRing.tex, Rect{ ((float)kTerr[terr][0] - ox) * z, ((float)kTerr[terr][1] - oy) * z,
                                                     (float)gHWRing.w * z, (float)gHWRing.h * z },
                                  Rect{ 0.0f, 0.0f, (float)gHWRing.w, (float)gHWRing.h });
        }
        if (Texture* dot = TextureManager::Get("mappointer")) {
            Renderer::SetColor({ 1.0f, 1.0f, 1.0f, 0.4f + 0.6f * pulse });
            Renderer::DrawCel(dot, 0, 0, sx, sy, true, z, z);
            Renderer::SetColor(Color4f::White());
        }
    }

    if (gHWDone) {
        for (int side = 0; side < 2; ++side) {
            const float bx = side == 0 ? 4.0f : 576.0f;
            Renderer::DrawFillRect(bx, 205.0f, 60.0f, 70.0f, { 0.0f, 0.0f, 0.0f, 0.55f });
            Renderer::DrawRect(bx, 205.0f, 60.0f, 70.0f, { 1.0f, 0.85f, 0.2f, 0.95f });
            FontRenderer::DrawString("RubberStampLET42", side == 0 ? "<" : ">", bx + 30.0f, 215.0f, { 1.0f, 1.0f, 1.0f, 1.0f }, 1.0f, ALIGN_CENTER);
        }
    }
    // Panel briefing + daftar musuh muncul setelah zoom selesai.
    const float a = HWSmooth((t - 1.9f) / 0.5f);
    if (a > 0.01f && idx < (int)mLevels.size()) {
        const LevelDef& level = mLevels[idx];
        Renderer::DrawFillRect(panelX, panelY, panelW, panelH, { 0.0f, 0.0f, 0.0f, 0.80f * a });
        Renderer::DrawRect(panelX, panelY, panelW, panelH, { 0.85f, 0.85f, 0.85f, 0.9f * a });
        FontRenderer::DrawString("RubberStampLET20", "MISI " + std::to_string(idx + 1) + ": " + level.name,
                                 panelX + 14.0f, panelY + 8.0f, { 1.0f, 0.85f, 0.2f, a });
        Renderer::DrawFillRect(panelX + 306.0f, panelY + 38.0f, 1.0f, panelH - 70.0f, { 1.0f, 1.0f, 1.0f, 0.25f * a });
        if (!level.intelList.empty())
            HWWrap("Normal", level.intelList[0].text, panelX + 14.0f, panelY + 38.0f, 282.0f, 0.7f,
                   { 1.0f, 1.0f, 1.0f, a }, panelY + panelH - 26.0f);

        // Musuh yang muncul di misi ini (dari waves.xml), nama dan senjata dari craft.xml.
        std::vector<const CraftDef*> foes;
        for (const WaveDef& w : level.waves) {
            for (const WaveCraftEntry& e : w.craftList) {
                auto it = mCraftDefs.find(e.craftId);
                if (it == mCraftDefs.end()) continue;
                bool dup = false;
                for (const CraftDef* f : foes) if (f == &it->second) dup = true;
                if (!dup) foes.push_back(&it->second);
            }
        }
        const float rowH = 32.0f;
        const int per = std::max(1, std::min(4, (int)((panelH - 52.0f - 26.0f) / rowH)));
        const int pages = std::max(1, ((int)foes.size() + per - 1) / per);
        const int page = ((int)((t - 1.9f) / 3.0f)) % pages;
        std::string head = "DAFTAR MUSUH";
        if (pages > 1) head += "  " + std::to_string(page + 1) + "/" + std::to_string(pages);
        FontRenderer::DrawString("Normal", head, panelX + 322.0f, panelY + 34.0f, { 0.3f, 1.0f, 0.3f, a }, 0.8f);
        float ey = panelY + 54.0f;
        const float boxX = panelX + 322.0f, boxW = 66.0f, boxH = rowH - 4.0f;
        const float textX = boxX + boxW + 8.0f, textW = panelX + panelW - 8.0f - textX;
        auto fitScale = [&](const std::string& tx, float sc) {
            const float wd = FontRenderer::GetStringWidth("Normal", tx, sc);
            return wd > textW ? std::max(0.35f, sc * textW / wd) : sc;
        };
        for (int n = page * per; n < (page + 1) * per && n < (int)foes.size(); ++n) {
            const CraftDef& c = *foes[n];
            Renderer::DrawFillRect(boxX, ey, boxW, boxH, { 0.10f, 0.13f, 0.18f, 0.9f * a });
            Renderer::DrawRect(boxX, ey, boxW, boxH, { 0.45f, 0.52f, 0.60f, 0.9f * a });
            std::string key = c.name;
            for (char& ch : key) ch = (char)std::tolower((unsigned char)ch);
            if (Texture* ft = TextureManager::Get(key)) {
                const float cw = (float)ft->GetCelWidth(), chh = (float)ft->GetCelHeight();
                if (cw > 0.0f && chh > 0.0f) {
                    const float sc = std::min(1.0f, std::min((boxW - 6.0f) / cw, (boxH - 4.0f) / chh));
                    Renderer::SetColor({ 1.0f, 1.0f, 1.0f, a });
                    Renderer::DrawCel(ft, 0, 0, boxX + boxW * 0.5f, ey + boxH * 0.5f, true, sc, sc);
                    Renderer::SetColor(Color4f::White());
                }
            }
            const float ns = fitScale(c.desc, 0.7f);
            FontRenderer::DrawString("Normal", c.desc, textX, ey + 1.0f, { 1.0f, 1.0f, 1.0f, a }, ns);
            if (!c.arms.empty() && c.arms != "None") {
                const float as = fitScale(c.arms, 0.5f);
                FontRenderer::DrawString("Normal", c.arms, textX, ey + 1.0f + FontRenderer::GetStringHeight("Normal", ns) + 2.0f,
                                         { 1.0f, 0.7f, 0.3f, a }, as);
            }
            ey += rowH;
        }
        FontRenderer::DrawString("Normal", "KETUK LAYAR UNTUK MULAI", SCREEN_WIDTH * 0.5f, panelY + panelH - 22.0f,
                                 { 0.6f, 1.0f, 0.6f, a * (0.6f + 0.4f * pulse) }, 1.0f, ALIGN_CENTER);
    } else if (a <= 0.01f) {
        FontRenderer::DrawString("RubberStampLET20", mCurrentLevelIndex < (int)mLevels.size() ? mLevels[mCurrentLevelIndex].name : std::string(),
                                 SCREEN_WIDTH * 0.5f, 14.0f, { 1.0f, 0.85f, 0.2f, 0.4f + 0.6f * pulse }, 1.0f, ALIGN_CENTER);
    }
    return;
    }
#endif
""")


# ===== v14b: dua mode kontrol (otomatis / manual) di menu Opsi, disimpan di settings.ini =====
sub("include/TouchButtons.h", "inline bool gTouchButtonsOn = false;", "inline bool gTouchButtonsOn = false;\ninline bool gManualAim = false;   // false = tembak otomatis, true = tahan layar untuk gerak + tembak")
sub(G, '            if (sscanf(line, " music = %d", &v) == 1) on = (v != 0);', r"""            if (sscanf(line, " music = %d", &v) == 1) on = (v != 0);
#ifdef __ANDROID__
            if (sscanf(line, " manual = %d", &v) == 1) gManualAim = (v != 0);
#endif""")
sub(G, r'        fprintf(f, "music=%d\nsurvival_best=%d\n", music ? 1 : 0, bestSurvival);', r"""        fprintf(f, "music=%d\nsurvival_best=%d\n", music ? 1 : 0, bestSurvival);
#ifdef __ANDROID__
        fprintf(f, "manual=%d\n", gManualAim ? 1 : 0);
#endif""")
sub(G, "static const float kOptRowY[2] = { 160.0f, 220.0f };", "static const float kOptRowY[3] = { 140.0f, 200.0f, 260.0f };")
sub(G, "    const int kRows = 2;", "    const int kRows = 3;")
sub(G, "        if (mOptionsSelection == 0) {\n            ToggleMusic();\n        } else {", r"""        if (mOptionsSelection == 0) {
            ToggleMusic();
        } else if (mOptionsSelection == 1) {
            gManualAim = !gManualAim;
            SaveSettings(AudioSystem::IsMusicEnabled(), mBestSurvival);
            AudioSystem::PlaySound("buttondown", 0.5f);
        } else {""")
sub(G, "    for (int i = 0; i < 2; ++i) {\n        bool sel = (mOptionsSelection == i);", "    for (int i = 0; i < 3; ++i) {\n        bool sel = (mOptionsSelection == i);")
# kontrol manual: tahan layar -> tank jalan ke arah jari dan menembak ke posisi jari
sub(G, "        board.SetTarget(tx, ty);\n        board.SetDriveOverride(true, axis);\n        board.SetFiring(true);\n    }\n#else", r"""        if (gManualAim) {
            const bool held = input.fingerDown;
            if (held) {
                tx = (int)std::max(0.0f, std::min(639.0f, input.touchX));
                ty = (int)std::min(input.touchY, (float)(ty0 - 4.0));
                if (input.touchY >= (float)(ty0 - 30.0)) {
                    // Jari di level tanah (musuh darat): tembak lurus mendatar ke sisi jari.
                    // Tanpa ini, saat tank sudah tepat di bawah jari, sudut bidik melonjak ke atas.
                    static int hwSide = 1;
                    const float dxs = input.touchX - (float)(320.0 + tx0);
                    if (dxs > 6.0f) hwSide = 1; else if (dxs < -6.0f) hwSide = -1;
                    ty = (int)ty0;
                    tx = (int)(320.0 + tx0) + hwSide * 300;
                }
            } else {
                tx = (int)tx0 + 320;
                ty = (int)ty0 - 200;
            }
            board.SetTarget(tx, ty);
            board.SetDriveOverride(true, axis);
            board.SetFiring(held);
        } else {
            board.SetTarget(tx, ty);
            board.SetDriveOverride(true, axis);
            board.SetFiring(true);
        }
    }
#else""")

# ===== v15: Armory bisa disentuh (pilih senjata, +, -, ADVANCE), tank tampil di lingkaran tengah =====
sub(G, '#include "TouchButtons.h"', '#include "TouchButtons.h"\n#include "game/Gfx.h"')
sub(G, "    constexpr int kWeapons = UP_STATIC - UP_ORBS + 1;\n", r"""    constexpr int kWeapons = UP_STATIC - UP_ORBS + 1;
#ifdef __ANDROID__
    if (input.touchPressed) {
        const float tx = input.touchX, ty = input.touchY;
        if (InRect(tx, ty, 235.0f, 410.0f, 170.0f, 70.0f)) {             // tombol ADVANCE
            AudioSystem::PlaySoundId(SND_BUTTONDOWN);
            mCurrentLevelIndex++;
            mState = (mCurrentLevelIndex >= NUM_CAMPAIGN_MISSIONS) ? STATE_TITLE : STATE_MISSION_SELECT;
            return;
        }
        static const float kRowY[3] = { 60.0f, 160.0f, 260.0f };
        for (int i = 0; i < kWeapons; ++i) {
            const bool left = i < 3;
            const float cy = kRowY[i % 3], bx = left ? 161.0f : 478.0f;
            if (!InRect(tx, ty, left ? 5.0f : 445.0f, cy - 48.0f, 190.0f, 96.0f)) continue;
            mArmorySelection = i;
            int& lv = mApp.up[UP_ORBS + i];
            if (InRect(tx, ty, bx - 24.0f, cy - 36.0f, 48.0f, 36.0f)) {         // tombol +
                if (mUpgradePoints > 0 && lv < 3) {
                    ++lv; --mUpgradePoints;
                    AudioSystem::PlaySoundId(SND_UPGRADE);
                } else {
                    AudioSystem::PlaySoundId(SND_DENIED);
                }
            } else if (InRect(tx, ty, bx - 24.0f, cy, 48.0f, 36.0f)) {          // tombol -
                if (lv > 0) { --lv; ++mUpgradePoints; AudioSystem::PlaySoundId(SND_BUTTONUP); }
                else AudioSystem::PlaySoundId(SND_DENIED);
            } else {
                AudioSystem::PlaySoundId(SND_MAPOVER);
            }
            break;
        }
        return;
    }
#endif
""")

sub(G, "    // Central screen: selected weapon and remaining points.\n", r"""#ifdef __ANDROID__
    {
        // Cahaya di sekeliling slot yang dipilih.
        if (Texture* g = TextureManager::Get("armoryglow")) {
            const float cy = (float)(mArmorySelection % 3) * 100.0f + 60.0f;
            const Rect area = { mArmorySelection < 3 ? 5.0f : 445.0f, cy - 48.0f, 190.0f, 96.0f };
            const Rect src = { area.x * g->width / 640.0f, area.y * g->height / 480.0f, area.w * g->width / 640.0f, area.h * g->height / 480.0f };
            Renderer::SetAdditiveBlend(true);
            Renderer::SetColor({ 1.0f, 1.0f, 1.0f, 0.55f + 0.25f * std::sin(mMenuGlowAnim) });
            Renderer::DrawTexture(g, area, src);
            Renderer::SetColor(Color4f::White());
            Renderer::SetAdditiveBlend(false);
        }
        // Tank beserta senjata yang sudah dipasang, di lingkaran hijau bawah.
        Gfx::Reset();
        const float s = 1.15f, tx = 320.0f, ty = 380.0f;
        const float now = (float)SDL_GetTicks() * 0.001f;
        auto spr = [&](const char* name, float x, float y, bool centered, int col, int row) {
            Texture* tex = TextureManager::Get(name);
            if (!tex) return;
            const int cw = tex->GetCelWidth(), ch = tex->GetCelHeight();
            const float dw = cw * s, dh = ch * s;
            Gfx::DrawImageRect(tex, (int)(centered ? x - dw * 0.5f : x), (int)(centered ? y - dh * 0.5f : y), (int)dw, (int)dh,
                               cw * col, ch * row, cw, ch);
        };
        const int gunCol = std::max(0, std::min(20, 10 + (int)std::lround(std::sin(now * 1.5f) * 7.0f)));
        const int tread = (int)(now * 6.0f) % 9;
        const int* up = mApp.up;
        spr("tankshadow", tx, ty + 22.0f * s, true, 0, 0);
        spr("tank", tx, ty, true, tread, 0);
        spr("gun", tx - 40.0f * s, ty - 52.0f * s, false, gunCol, up[UP_SPREAD]);
        if (up[UP_LASER] > 0) spr("lasers", tx - 40.0f * s, ty - 42.0f * s, false, gunCol, up[UP_LASER] - 1);
        if (up[UP_FLAK] > 0) spr("flakguns", tx - 40.0f * s, ty - 52.0f * s, false, gunCol, up[UP_FLAK] - 1);
        if (up[UP_HOMING] > 0) spr("homing", tx, ty - 2.0f * s, true, up[UP_HOMING] - 1, 0);
        if (up[UP_STATIC] > 0) spr("staticstrike", tx, ty + 4.0f * s, true, 0, up[UP_STATIC] - 1);
        const int nr = up[UP_ROCKETS];
        if (nr > 0) {
            const double a = (gunCol * 9.0 - 4.0) * 0.017453292520882225, side = a + 1.5707963268794;
            const double bx = tx - std::cos(a) * 12.0 * s, by = (ty - 12.0 * s) - std::sin(a) * 12.0 * s;
            for (int i = 0; i < nr; ++i) {
                int off = (90 / nr) * i;
                if (nr > 1) off += (nr == 3 ? -8 : 0) - 22;
                spr("rocketpod", (float)(bx - std::cos(side) * off * s), (float)(by - std::sin(side) * off * s), true, gunCol, 0);
            }
        }
        const int no = std::min(up[UP_ORBS], 3);
        for (int i = 0; i < no; ++i) {
            const float th = now * 1.6f + i * 6.2831853f / (float)no;
            spr("orb", tx + 78.0f * std::cos(th), ty - 18.0f + 24.0f * std::sin(th), true, 0, 0);
        }
    }
#endif
    // Central screen: selected weapon and remaining points.
""")

sub(G, """    FontRenderer::DrawString("Normal", "POINTS: " + std::to_string(mUpgradePoints), 316.0f, 140.0f,
                             { 0.6f, 1.0f, 0.6f, 1.0f }, 1.0f, ALIGN_CENTER);""", r"""    FontRenderer::DrawString("Normal", "POINTS: " + std::to_string(mUpgradePoints), 316.0f, 140.0f,
                             { 0.6f, 1.0f, 0.6f, 1.0f }, 1.0f, ALIGN_CENTER);
#ifdef __ANDROID__
    {
        static const char* kDesc[WEAPON_COUNT] = {
            "Bola pelindung mengorbit tank dan menangkis peluru musuh.",
            "Rudal pengejar otomatis mengunci pesawat musuh.",
            "Sinar laser menembus dan melukai banyak musuh sekaligus.",
            "Roket tambahan ditembakkan bersama meriam utama.",
            "Meriam flak meledak di udara, bagus untuk kerumunan.",
            "Sambaran listrik menyambar musuh di sekitar tank.",
        };
        const int lv = std::clamp(mApp.up[UP_ORBS + mArmorySelection], 0, 3);
        FontRenderer::DrawString("Normal", "LEVEL: " + std::to_string(lv) + "/3", 316.0f, 168.0f,
                                 { 1.0f, 0.85f, 0.2f, 1.0f }, 0.9f, ALIGN_CENTER);
        HWWrap("Normal", kDesc[mArmorySelection], 246.0f, 198.0f, 148.0f, 0.62f, { 0.8f, 1.0f, 0.8f, 1.0f }, 268.0f);
        FontRenderer::DrawString("Normal", "KETUK + / - UNTUK UPGRADE", 316.0f, 252.0f, { 0.5f, 0.5f, 0.5f, 1.0f }, 0.55f, ALIGN_CENTER);
    }
#endif""")


# ===== v15: peringatan boss (tempelan DANGER + sirene), suara awal duel boss, suara menang =====
sub("include/game/Board.h", "    int mNoNukeMsg = 0;         // +0x1dc", "    int mNoNukeMsg = 0;         // +0x1dc\n    int mBossWarn = 0;          // peringatan boss: hitung mundur dalam tick")
sub("src/game/Board.cpp", "    mBoss = boss.get();\n    mBossBarHidden = true;\n", """    mBoss = boss.get();
    mBossBarHidden = true;
    mBossWarn = 450;
    AudioSystem::PlaySoundId(SND_V_DANGER, 0);
    AudioSystem::PlaySoundId(SND_AIRRAID, 0);
    AudioSystem::PlaySoundId(SND_ALERT, 0);
""")
sub("src/game/Board.cpp", "    for (auto& m : mMessages) {\n        for (auto& z : m.z) z -= 0.3;\n    }", """    if (mBossWarn > 0) {
        --mBossWarn;
        if (mBossWarn > 0 && mBossWarn % 90 == 0) AudioSystem::PlaySoundId(SND_ALERT, 0);   // bip alarm berulang
    }
    for (auto& m : mMessages) {
        for (auto& z : m.z) z -= 0.3;
    }""")
sub("src/game/Board.cpp", "        if (c.get() == mBoss && mBoss->hittable) mBossBarHidden = false;", """        if (c.get() == mBoss && mBoss->hittable) {
            if (mBossBarHidden) AudioSystem::PlaySoundId(SND_BIGTHUD, 0);   // duel boss dimulai
            mBossBarHidden = false;
        }""")
sub("src/game/Board.cpp", "    AudioSystem::PlaySoundId(SND_BOSSBLAST, 0);\n    mGasX = 480.0;", """    AudioSystem::PlaySoundId(SND_BOSSBLAST, 0);
    mBossWarn = 0;
    mGasX = 480.0;""")
sub("src/game/Board.cpp", "    DrawMessages();\n    DrawHUD();", r"""    if (mBossWarn > 0) {
        const float t = (float)(450 - mBossWarn);
        const float blink = 0.5f + 0.5f * std::sin(t * 0.22f);
        Renderer::DrawFillRect(0.0f, 0.0f, 640.0f, 480.0f, { 1.0f, 0.0f, 0.0f, 0.08f + 0.14f * blink });
        const float fade = std::min(1.0f, std::min(t / 20.0f, (float)mBossWarn / 40.0f));
        const float zoom = (1.0f + std::max(0.0f, 1.0f - t / 25.0f) * 2.0f) * 2.2f;   // masuk dari besar, lalu mengecil
        if (Texture* d = Img("danger")) {
            Renderer::SetColor({ 1.0f, 1.0f, 1.0f, fade });
            Renderer::DrawCel(d, 0, 0, 320.0f, 190.0f, true, zoom, zoom);
            Renderer::SetColor(Color4f::White());
        }
        FontRenderer::DrawString("RubberStampLET20", "BOSS MENDEKAT!", 320.0f, 300.0f,
                                 { 1.0f, 1.0f, 0.2f, fade * (0.6f + 0.4f * blink) }, 1.0f, ALIGN_CENTER);
    }
    DrawMessages();
    DrawHUD();""")


# ===== v15: perbaikan suara =====
# 1) Cooldown suara hanya berdetak saat bermain, jadi di Armory/Debrief suara kedua dst. diam. Detakkan juga di luar permainan.
sub("src/core/GameEngine.cpp", "    mMenuGlowAnim += 3.0f * dt;\n", """    mMenuGlowAnim += 3.0f * dt;
    if (mState != STATE_PLAYING) {
        static float sndAcc = 0.0f;
        sndAcc = std::min(sndAcc + dt * 100.0f, 20.0f);
        while (sndAcc >= 1.0f) { sndAcc -= 1.0f; AudioSystem::Tick(); }
    }
""")
# 2) Suara debrief: suara menang sudah dimainkan saat boss tumbang; di sini pakai suara statistik.
sub("src/core/GameEngine.cpp", "        AudioSystem::PlaySoundId(SND_V_LEVELCOMPLETE);\n        mState = STATE_DEBRIEF;", "        AudioSystem::PlaySoundId(SND_STATS);\n        mState = STATE_DEBRIEF;")
# 3) Android membedakan huruf besar/kecil: file Swoosh.ogg tidak ketemu sebagai "swoosh". Coba huruf pertama kapital, dan catat yang hilang ke log.txt.
sub("src/platform/AudioSystem.cpp", "    bool exists = Vfs::Exists(resolved);\n", r"""    bool exists = Vfs::Exists(resolved);
#ifdef __ANDROID__
    if (!exists && !name.empty() && name[0] >= 'a' && name[0] <= 'z') {
        std::string capPath = std::string("Sounds/") + (char)(name[0] - 32) + name.substr(1);
        if (capPath.find('.') == std::string::npos) capPath += ".ogg";
        std::string capResolved = Vfs::Resolve(capPath);
        if (Vfs::Exists(capResolved)) { resolved = capResolved; exists = true; }
    }
    if (!exists) std::cerr << "[sfx] tidak ditemukan: " << path << std::endl;
#endif
""")
sub("src/platform/AudioSystem.cpp", "    Mix_Chunk* chunk = exists ? Mix_LoadWAV(resolved.c_str()) : nullptr;\n", r"""    Mix_Chunk* chunk = exists ? Mix_LoadWAV(resolved.c_str()) : nullptr;
#ifdef __ANDROID__
    if (exists && !chunk) std::cerr << "[sfx] gagal decode: " << resolved << " " << Mix_GetError() << std::endl;
#endif
""")


# ===== v16: SFX lebih keras, musik battle benar, auto-save + lanjut kampanye, tombol KEMBALI di Armory =====
# 1) SFX lebih keras: penguatan sampel saat suara dimuat (volume chunk SDL_mixer maksimum hanya 128, tidak bisa lebih).
#    Ubah hwGain (3.0f) kalau masih kurang/terlalu keras.
sub("src/platform/AudioSystem.cpp", '    if (exists && !chunk) std::cerr << "[sfx] gagal decode: " << resolved << " " << Mix_GetError() << std::endl;\n',
r"""    if (exists && !chunk) std::cerr << "[sfx] gagal decode: " << resolved << " " << Mix_GetError() << std::endl;
    if (chunk && chunk->abuf && chunk->alen > 1) {
        int hwF = 0, hwC = 0; Uint16 hwFmt = 0;
        Mix_QuerySpec(&hwF, &hwFmt, &hwC);
        const float hwGain = 3.0f;
        if (hwFmt == AUDIO_S16SYS) {
            Sint16* p = (Sint16*)chunk->abuf;
            const size_t n = chunk->alen / 2;
            for (size_t i = 0; i < n; ++i) {
                float v = p[i] * hwGain;
                if (v > 32767.0f) v = 32767.0f;
                if (v < -32768.0f) v = -32768.0f;
                p[i] = (Sint16)v;
            }
        } else if (hwFmt == AUDIO_F32SYS) {
            float* p = (float*)chunk->abuf;
            const size_t n = chunk->alen / 4;
            for (size_t i = 0; i < n; ++i) {
                float v = p[i] * hwGain;
                p[i] = v > 1.0f ? 1.0f : (v < -1.0f ? -1.0f : v);
            }
        }
    }
""")

# 2) Musik battle: AtomicTank.mo3 tidak bisa diputar di Android, jadi sebelumnya jatuh ke LoveTheme (musik menu).
#    Sekarang dipakai Music/AtomicTank.ogg (bagian InGame) dan Music/BossTheme.ogg (bagian boss), hasil konversi.
sub("src/platform/AudioSystem.cpp", "                if (Vfs::Exists(lt)) resolved = lt;\n",
    '                if (Vfs::Exists(lt) && playPath.find("BossTheme") == std::string::npos) resolved = lt;\n')
sub("src/game/Board.cpp", "    mBossWarn = 450;\n", '    mBossWarn = 450;\n    AudioSystem::PlayMusic("Music/BossTheme.ogg");   // musik duel boss\n')
sub("src/game/Board.cpp", "    mBossWarn = 0;\n    mGasX = 480.0;", "    mBossWarn = 0;\n    AudioSystem::StopMusic();   // boss tumbang: musik berhenti, suara menang terdengar jelas\n    mGasX = 480.0;")

# 3) Simpan / lanjut kampanye (progress.sav di folder data)
sub(G, '#include "game/Gfx.h"', r"""#include "game/Gfx.h"
#include <cstdio>
#ifdef __ANDROID__
#include <jni.h>
#endif
namespace HeavyWeapon {
#ifdef __ANDROID__
// Kemajuan kampanye: misi berikutnya, poin upgrade, dan level senjata. Disimpan di ./progress.sav (folder HeavyWeapon).
static bool gHWDone = false;   // kampanye pernah tamat: layar peta boleh memilih misi
static int HWUpIdx(int* idx) {
    int n = 0;
    idx[n++] = UP_SPREAD;
    for (int i = UP_ORBS; i <= UP_STATIC && n < 16; ++i) idx[n++] = i;
    return n;
}
static void HWSaveProgress(int level, int points, const int* up) {
    int idx[16];
    const int n = HWUpIdx(idx);
    FILE* f = fopen("./progress.sav", "w");
    if (!f) return;
    fprintf(f, "level=%d\npoints=%d\ndone=%d\n", level, points, gHWDone ? 1 : 0);
    for (int k = 0; k < n; ++k) fprintf(f, "up%d=%d\n", k, up[idx[k]]);
    fclose(f);
}
static bool HWLoadProgress(int& level, int& points, int* up) {
    FILE* f = fopen("./progress.sav", "r");
    if (!f) return false;
    int idx[16];
    const int n = HWUpIdx(idx);
    int lv = -1, pt = 0, vals[16] = { 0 };
    char line[128];
    while (fgets(line, sizeof line, f)) {
        int a = 0, b = 0;
        if (sscanf(line, "level=%d", &a) == 1) lv = a;
        else if (sscanf(line, "points=%d", &a) == 1) pt = a;
        else if (sscanf(line, "done=%d", &a) == 1) gHWDone = (a != 0);
        else if (sscanf(line, "up%d=%d", &a, &b) == 2 && a >= 0 && a < n) vals[a] = b;
    }
    fclose(f);
    if (lv < 0) return false;
    for (int k = 0; k < n; ++k) up[idx[k]] = vals[k] < 0 ? 0 : (vals[k] > 3 ? 3 : vals[k]);
    level = lv; points = pt;
    return true;
}
// lv >= jumlah misi = kampanye tamat: simpanan TIDAK dihapus, hanya ditandai tamat (misi bisa dipilih ulang).
#define HW_SAVE_AT(lv) do { int hwL = (lv); if (hwL >= NUM_CAMPAIGN_MISSIONS) { gHWDone = true; hwL = NUM_CAMPAIGN_MISSIONS - 1; } HWSaveProgress(hwL, mUpgradePoints, mApp.up); } while (0)
#endif
}""")

# Dari Title menekan MISSION -> lanjutkan dari simpanan (misi berikutnya + upgrade)
sub("src/core/GameEngine.cpp", "    if (mState != STATE_PLAYING) {\n        static float sndAcc = 0.0f;", r"""#ifdef __ANDROID__
    {
        static bool hwLoadHidden = false;
        if (!hwLoadHidden) {
            hwLoadHidden = true;   // frame pertama: tutup layar loading
            JNIEnv* env = (JNIEnv*)SDL_AndroidGetJNIEnv();
            jobject act = (jobject)SDL_AndroidGetActivity();
            if (env && act) {
                jclass cls = env->GetObjectClass(act);
                jmethodID mid = cls ? env->GetMethodID(cls, "hideLoading", "()V") : nullptr;
                if (mid) env->CallVoidMethod(act, mid);
                if (env->ExceptionCheck()) env->ExceptionClear();
                if (cls) env->DeleteLocalRef(cls);
                env->DeleteLocalRef(act);
            }
        }
        static int hwPrevState = -1;
        const int hwCur = (int)mState;
        if (hwPrevState == (int)STATE_TITLE && hwCur == (int)STATE_MISSION_SELECT) {
            int lv = 0, pts = 0;
            if (HWLoadProgress(lv, pts, mApp.up) && lv < NUM_CAMPAIGN_MISSIONS) {
                mCurrentLevelIndex = lv;
                mUpgradePoints = pts;
            }
        }
        hwPrevState = hwCur;
    }
#endif
    if (mState != STATE_PLAYING) {
        static float sndAcc = 0.0f;""")

# Menu jeda -> SIMPAN & KE MENU (kampanye saja, bukan Survival)
sub(G, '            mState = STATE_TITLE;\n            AudioSystem::PlayMusic("Music/LoveTheme.ogg");\n            return;\n',
r"""            if (!(mBoard && mBoard->Survival())) HW_SAVE_AT(mCurrentLevelIndex);
            mState = STATE_TITLE;
            AudioSystem::PlayMusic("Music/LoveTheme.ogg");
            return;
""")

# Armory: simpan otomatis saat masuk dan setiap upgrade; tombol KEMBALI; ADVANCE menyimpan misi berikutnya
sub(G, "    if (input.touchPressed) {\n        const float tx = input.touchX, ty = input.touchY;\n", r"""    {
        static uint32_t hwArmLast = 0;
        const uint32_t hwNow = SDL_GetTicks();
        if (hwNow - hwArmLast > 400) HW_SAVE_AT(mCurrentLevelIndex + 1);   // baru masuk Armory
        hwArmLast = hwNow;
    }
    if (input.touchPressed) {
        const float tx = input.touchX, ty = input.touchY;
        if (InRect(tx, ty, 10.0f, 418.0f, 150.0f, 54.0f)) {                   // tombol KEMBALI
            AudioSystem::PlaySoundId(SND_BUTTONDOWN);
            HW_SAVE_AT(mCurrentLevelIndex + 1);
            mState = STATE_TITLE;
            AudioSystem::PlayMusic("Music/LoveTheme.ogg");
            return;
        }
""")
sub(G, "            mCurrentLevelIndex++;\n            mState = (mCurrentLevelIndex >= NUM_CAMPAIGN_MISSIONS) ? STATE_TITLE : STATE_MISSION_SELECT;\n",
       "            mCurrentLevelIndex++;\n            HW_SAVE_AT(mCurrentLevelIndex);\n            mState = (mCurrentLevelIndex >= NUM_CAMPAIGN_MISSIONS) ? STATE_TITLE : STATE_MISSION_SELECT;\n")
sub(G, "                    ++lv; --mUpgradePoints;\n", "                    ++lv; --mUpgradePoints;\n                    HW_SAVE_AT(mCurrentLevelIndex + 1);\n")
sub(G, "if (lv > 0) { --lv; ++mUpgradePoints; AudioSystem::PlaySoundId(SND_BUTTONUP); }", "if (lv > 0) { --lv; ++mUpgradePoints; AudioSystem::PlaySoundId(SND_BUTTONUP); HW_SAVE_AT(mCurrentLevelIndex + 1); }")
sub(G, "    // Central screen: selected weapon and remaining points.\n", r"""#ifdef __ANDROID__
    {
        Renderer::DrawFillRect(10.0f, 418.0f, 150.0f, 54.0f, { 0.15f, 0.12f, 0.02f, 0.85f });
        Renderer::DrawRect(10.0f, 418.0f, 150.0f, 54.0f, { 1.0f, 0.8f, 0.2f, 0.95f });
        FontRenderer::DrawString("Normal", "KEMBALI", 85.0f, 426.0f, { 1.0f, 1.0f, 1.0f, 1.0f }, 1.0f, ALIGN_CENTER);
        FontRenderer::DrawString("Normal", "OTOMATIS TERSIMPAN", 85.0f, 450.0f, { 0.6f, 1.0f, 0.6f, 1.0f }, 0.5f, ALIGN_CENTER);
    }
#endif
    // Central screen: selected weapon and remaining points.
""")


# ===== v17: GET READY di awal stage, musik battle lebih pelan, tombol SIMPAN, menu OPSI/JEDA baru, layar HEROES =====
import re

# 1) GET READY + suaranya (id 57, sama dengan saat tank hidup lagi) di awal setiap stage
sub("include/game/Board.h", "    int mBossWarn = 0;          // peringatan boss: hitung mundur dalam tick",
    "    int mBossWarn = 0;          // peringatan boss: hitung mundur dalam tick\n    int mHWReadyTick = 0;       // penghitung untuk GET READY di awal stage")
sub("src/game/Board.cpp", "    if (mBossWarn > 0) {\n        --mBossWarn;",
r"""    if (mHWReadyTick < 60 && ++mHWReadyTick == 60) {
        AudioSystem::PlaySoundId(57, 0);
        ShowMessage("GET READY");
    }
    if (mBossWarn > 0) {
        --mBossWarn;""")

# 2) Volume musik saat bertempur (0-128). Kecilkan/besarkan angka HW_BATTLE_VOL sesuai selera.
sub(G, "    if (mState != STATE_PLAYING) {\n        static float sndAcc = 0.0f;",
r"""#ifdef __ANDROID__
    {
        const int HW_BATTLE_VOL = 72, HW_MENU_VOL = 128;
        static bool hwBattle = false;
        if (mState == STATE_PLAYING) hwBattle = true;
        else if (mState == STATE_TITLE || mState == STATE_MISSION_SELECT || mState == STATE_DEBRIEF) hwBattle = false;
        Mix_VolumeMusic(hwBattle ? HW_BATTLE_VOL : HW_MENU_VOL);
    }
#endif
    if (mState != STATE_PLAYING) {
        static float sndAcc = 0.0f;""")

# Alat gambar bersama untuk OPSI, JEDA, dan HEROES
sub(G, "#define HW_SAVE_AT(lv)", r"""static bool gHWHeroes = false;      // layar HEROES terbuka
static uint32_t gHWSavedAt = 0;     // waktu tombol SIMPAN ditekan
// Semua teks menu memakai font "Normal" yang jaraknya rapat; y = titik tengah vertikal.
static void HWText(const std::string& t, float x, float cy, float sc, const Color4f& col, bool center) {
    const float y = cy - FontRenderer::GetStringHeight("Normal", sc) * 0.5f;
    if (center) FontRenderer::DrawString("Normal", t, x, y, col, sc, ALIGN_CENTER);
    else FontRenderer::DrawString("Normal", t, x, y, col, sc);
}
static void HWPanel(const char* title, float y, float h, bool overStage = false) {
    if (overStage) {
        Renderer::DrawFillRect(0.0f, 0.0f, 640.0f, 480.0f, { 0.0f, 0.0f, 0.0f, 0.45f });
    } else {
        Renderer::DrawFillRect(0.0f, 0.0f, 640.0f, 480.0f, { 0.0f, 0.0f, 0.0f, 1.0f });
        if (Texture* bg = TextureManager::Get("mainmenu")) {
            Renderer::SetColor({ 0.28f, 0.28f, 0.34f, 1.0f });
            Renderer::DrawTexture(bg, Rect{ 0.0f, 0.0f, 640.0f, 480.0f }, Rect{ 0.0f, 0.0f, (float)bg->width, (float)bg->height });
            Renderer::SetColor(Color4f::White());
        }
    }
    Renderer::DrawFillRect(120.0f, y, 400.0f, h, { 0.05f, 0.06f, 0.08f, overStage ? 0.85f : 0.93f });
    Renderer::DrawRect(120.0f, y, 400.0f, h, { 0.75f, 0.78f, 0.82f, 1.0f });
    Renderer::DrawRect(124.0f, y + 4.0f, 392.0f, h - 8.0f, { 0.35f, 0.37f, 0.40f, 1.0f });
    Renderer::DrawFillRect(124.0f, y + 4.0f, 392.0f, 50.0f, { 0.22f, 0.12f, 0.02f, 1.0f });
    Renderer::DrawFillRect(124.0f, y + 54.0f, 392.0f, 3.0f, { 1.0f, 0.65f, 0.1f, 1.0f });
    HWText(title, 320.0f, y + 29.0f, 1.8f, { 1.0f, 0.72f, 0.12f, 1.0f }, true);
}
// Tombol: label di tengah, atau label di kiri dan nilainya di kanan.
static void HWButton(float y, float h, const std::string& label, const std::string& value, bool lit) {
    Renderer::DrawFillRect(170.0f, y, 300.0f, h, { 0.05f, 0.14f, lit ? 0.55f : 0.32f, 1.0f });
    Renderer::DrawFillRect(172.0f, y + 2.0f, 296.0f, h * 0.4f, { 0.3f, 0.55f, 1.0f, 0.22f });
    Renderer::DrawRect(170.0f, y, 300.0f, h, { 0.4f, lit ? 1.0f : 0.75f, 1.0f, 1.0f });
    const float cy = y + h * 0.5f;
    const Color4f gold = { 1.0f, 0.88f, 0.45f, 1.0f };
    if (value.empty()) {
        HWText(label, 320.0f, cy, 1.15f, gold, true);
    } else {
        HWText(label, 190.0f, cy, 1.15f, gold, false);
        HWText(value, 406.0f, cy, 1.15f, { 0.4f, 1.0f, 0.4f, 1.0f }, true);
    }
}
#define HW_SAVE_AT(lv)""")

# 3) Menu JEDA: tambah tombol SIMPAN
s = (R/G).read_text()
a = s.index("    // Menu jeda: LANJUT / MUSIK")
z = s.index("    return;\n#endif\n    if (input.musicTogglePressed ||", a)
s = s[:a] + r"""    // Menu jeda: LANJUT / SIMPAN / MUSIK / KONTROL / KE MENU UTAMA.
    if (input.pausePressed || input.confirmPressed) { mState = STATE_PLAYING; return; }
    if (input.touchPressed) {
        const float x = input.touchX, y = input.touchY;
        const bool survival = mBoard && mBoard->Survival();
        if (InRect(x, y, 170.0f, 112.0f, 300.0f, 46.0f)) { mState = STATE_PLAYING; return; }
        if (InRect(x, y, 170.0f, 168.0f, 300.0f, 46.0f)) {
            if (!survival) {
                HW_SAVE_AT(mCurrentLevelIndex);
                gHWSavedAt = SDL_GetTicks();
                AudioSystem::PlaySound("buttondown", 0.5f);
            } else {
                AudioSystem::PlaySound("denied", 0.5f);
            }
            return;
        }
        if (InRect(x, y, 170.0f, 224.0f, 300.0f, 46.0f)) { ToggleMusic(); return; }
        if (InRect(x, y, 170.0f, 280.0f, 300.0f, 46.0f)) {
            gManualAim = !gManualAim;
            SaveSettings(AudioSystem::IsMusicEnabled(), mBestSurvival);
            AudioSystem::PlaySound("buttondown", 0.5f);
            return;
        }
        if (InRect(x, y, 170.0f, 336.0f, 300.0f, 46.0f)) {
            if (!survival) HW_SAVE_AT(mCurrentLevelIndex);
            mState = STATE_TITLE;
            AudioSystem::PlayMusic("Music/LoveTheme.ogg");
            return;
        }
    }
""" + s[z:]
a = s.index("void GameEngine::RenderPaused() {\n#ifdef __ANDROID__\n")
a = s.index("#ifdef __ANDROID__\n", a)
z = s.index("    return;\n#endif\n", a)
s = s[:a] + r"""#ifdef __ANDROID__
    {
        if (mBoard) mBoard->Draw();           // latar = stage yang sedang dimainkan
        Renderer::SetColor(Color4f::White());
        HWPanel("JEDA", 46.0f, 388.0f, true);
        const bool survival = mBoard && mBoard->Survival();
        const bool saved = gHWSavedAt != 0 && SDL_GetTicks() - gHWSavedAt < 1500;
        HWButton(112.0f, 46.0f, "LANJUT", "", true);
        HWButton(168.0f, 46.0f, survival ? "SIMPAN (KHUSUS MISI)" : (saved ? "TERSIMPAN!" : "SIMPAN"), "", saved);
        HWButton(224.0f, 46.0f, "MUSIK", AudioSystem::IsMusicEnabled() ? "HIDUP" : "MATI", false);
        HWButton(280.0f, 46.0f, "KONTROL", gManualAim ? "MANUAL" : "OTOMATIS", false);
        HWButton(336.0f, 46.0f, "KE MENU UTAMA", "", false);
        FontRenderer::DrawString("Normal", "SIMPAN MENYIMPAN MISI DAN UPGRADE", 320.0f, 396.0f, { 0.65f, 0.65f, 0.65f, 1.0f }, 0.6f, ALIGN_CENTER);
    }
""" + s[z:]

# 4) Menu OPSI baru (posisi baris tetap sama supaya sentuhan tetap pas)
def atStart(src, name, code):
    m = re.search(r"void GameEngine::" + name + r"\([^)]*\)\s*(const\s*)?\{[ \t]*\n", src)
    assert m, "patch gagal: fungsi " + name + " tidak ditemukan"
    return src[:m.end()] + code + src[m.end():]

s = atStart(s, "RenderOptions", r"""#ifdef __ANDROID__
    {
        HWPanel("OPSI", 70.0f, 350.0f);
        HWButton(140.0f, 40.0f, "MUSIK", AudioSystem::IsMusicEnabled() ? "HIDUP" : "MATI", mOptionsSelection == 0);
        HWButton(200.0f, 40.0f, "KONTROL", gManualAim ? "MANUAL" : "OTOMATIS", mOptionsSelection == 1);
        HWButton(260.0f, 40.0f, "KEMBALI", "", mOptionsSelection == 2);
        FontRenderer::DrawString("Normal", gManualAim ? "MANUAL: TAHAN LAYAR UNTUK GERAK DAN TEMBAK" : "OTOMATIS: GESER JARI, TANK MENEMBAK SENDIRI",
                                 320.0f, 328.0f, { 0.75f, 0.9f, 1.0f, 1.0f }, 0.6f, ALIGN_CENTER);
        FontRenderer::DrawString("Normal", "KETUK PILIHAN UNTUK MENGUBAH", 320.0f, 382.0f, { 0.6f, 0.6f, 0.6f, 1.0f }, 0.6f, ALIGN_CENTER);
        return;
    }
#endif
""")

# 5) HEROES: layar rekor (sebelumnya tombol ini hanya berbunyi "ditolak")
s = atStart(s, "UpdateTitle", r"""#ifdef __ANDROID__
    {
        const InputState& hwIn = InputManager::GetState();
        if (gHWHeroes) {
            if (hwIn.touchPressed || hwIn.pausePressed) {
                gHWHeroes = false;
                AudioSystem::PlaySound("buttonup", 0.5f);
            }
            return;
        }
        if (hwIn.touchPressed && hwIn.touchX >= 450.0f && hwIn.touchX <= 620.0f && hwIn.touchY >= 190.0f && hwIn.touchY <= 238.0f) {
            gHWHeroes = true;
            AudioSystem::PlaySound("buttondown", 0.5f);
            return;
        }
    }
#endif
""")
s = atStart(s, "RenderTitle", r"""#ifdef __ANDROID__
    if (gHWHeroes) {
        int up[64] = { 0 }, lv = 0, pts = 0, total = 0;
        const bool has = HWLoadProgress(lv, pts, up);
        int idx[16];
        const int n = HWUpIdx(idx);
        for (int k = 0; k < n; ++k) total += up[idx[k]];
        char best[32];
        snprintf(best, sizeof best, "%d:%02d", mBestSurvival / 60, mBestSurvival % 60);
        HWPanel("HEROES", 70.0f, 350.0f);
        FontRenderer::DrawString("Normal", "REKOR DAN KEMAJUANMU", 320.0f, 134.0f, { 0.75f, 0.9f, 1.0f, 1.0f }, 0.8f, ALIGN_CENTER);
        HWButton(164.0f, 40.0f, "BERTAHAN", best, false);
        HWButton(212.0f, 40.0f, "MISI", gHWDone ? "TAMAT" : std::to_string(has ? lv + 1 : 1), false);
        HWButton(260.0f, 40.0f, "UPGRADE", std::to_string(total), false);
        HWButton(308.0f, 40.0f, "SISA POIN", std::to_string(has ? pts : 0), false);
        FontRenderer::DrawString("Normal", "KETUK LAYAR UNTUK KEMBALI", 320.0f, 382.0f, { 0.6f, 0.6f, 0.6f, 1.0f }, 0.7f, ALIGN_CENTER);
        return;
    }
#endif
""")
s = s.replace('#include "game/Gfx.h"', '#include "game/Gfx.h"\n#include "TextureManager.h"\n#include <SDL2/SDL_mixer.h>', 1)
(R/G).write_text(s)


# ===== v19: TENTANG developer (link IG/FB) dan konfirmasi keluar =====
sub(G, "static uint32_t gHWSavedAt = 0;     // waktu tombol SIMPAN ditekan",
    "static uint32_t gHWSavedAt = 0;     // waktu tombol SIMPAN ditekan\nstatic bool gHWAbout = false;       // layar TENTANG terbuka\nstatic bool gHWAskQuit = false;     // konfirmasi keluar terbuka\nstatic bool HWHit(float x, float y, float l, float t, float w, float h) { return x >= l && x <= l + w && y >= t && y <= t + h; }")
s = (R/G).read_text()
# geser teks petunjuk di OPSI supaya ada tempat untuk tombol TENTANG
for old, new_ in (("320.0f, 328.0f, { 0.75f", "320.0f, 372.0f, { 0.75f"), ("320.0f, 382.0f, { 0.6f, 0.6f, 0.6f, 1.0f }, 0.6f", "320.0f, 396.0f, { 0.6f, 0.6f, 0.6f, 1.0f }, 0.6f")):
    assert old in s, "patch gagal: " + old
    s = s.replace(old, new_, 1)
s = atStart(s, "UpdateOptions", r"""#ifdef __ANDROID__
    {
        const InputState& hwIn = InputManager::GetState();
        const float x = hwIn.touchX, y = hwIn.touchY;
        if (gHWAbout) {
            if (hwIn.pausePressed || (hwIn.touchPressed && HWHit(x, y, 170.0f, 336.0f, 300.0f, 44.0f))) {
                gHWAbout = false;
                AudioSystem::PlaySound("buttonup", 0.5f);
            } else if (hwIn.touchPressed && HWHit(x, y, 170.0f, 212.0f, 300.0f, 44.0f)) {
                SDL_OpenURL("https://www.instagram.com/fiqq_god/");
            } else if (hwIn.touchPressed && HWHit(x, y, 170.0f, 268.0f, 300.0f, 44.0f)) {
                SDL_OpenURL("https://www.facebook.com/share/1PWsaAvn6k/");
            }
            return;
        }
        if (hwIn.touchPressed && HWHit(x, y, 170.0f, 318.0f, 300.0f, 44.0f)) {
            gHWAbout = true;
            AudioSystem::PlaySound("buttondown", 0.5f);
            return;
        }
    }
#endif
""")
s = atStart(s, "RenderOptions", r"""#ifdef __ANDROID__
    if (gHWAbout) {
        HWPanel("TENTANG", 70.0f, 350.0f);
        FontRenderer::DrawString("Normal", "TENTANG DEVELOPER", 320.0f, 140.0f, { 0.75f, 0.9f, 1.0f, 1.0f }, 0.8f, ALIGN_CENTER);
        FontRenderer::DrawString("Normal", "Port Android by : FiqStudio", 320.0f, 172.0f, { 1.0f, 0.85f, 0.2f, 1.0f }, 1.0f, ALIGN_CENTER);
        HWButton(212.0f, 44.0f, "", "", false);
        FontRenderer::DrawString("Normal", "IG : @fiqq_god", 320.0f, 224.0f, Color4f::White(), 1.0f, ALIGN_CENTER);
        HWButton(268.0f, 44.0f, "", "", false);
        FontRenderer::DrawString("Normal", "FACEBOOK : FiqStudio", 320.0f, 280.0f, Color4f::White(), 1.0f, ALIGN_CENTER);
        HWButton(336.0f, 44.0f, "KEMBALI", "", true);
        FontRenderer::DrawString("Normal", "KETUK IG ATAU FACEBOOK UNTUK MEMBUKA", 320.0f, 394.0f, { 0.6f, 0.6f, 0.6f, 1.0f }, 0.6f, ALIGN_CENTER);
        return;
    }
#endif
""")
# tombol TENTANG digambar bersama tombol OPSI lainnya
old = 'HWButton(260.0f, 40.0f, "KEMBALI", "", mOptionsSelection == 2);'
assert old in s
s = s.replace(old, old + '\n        HWButton(320.0f, 40.0f, "TENTANG", "", false);', 1)
s = atStart(s, "UpdateTitle", r"""#ifdef __ANDROID__
    {
        const InputState& hwIn = InputManager::GetState();
        const float x = hwIn.touchX, y = hwIn.touchY;
        if (gHWAskQuit) {
            if (hwIn.touchPressed && HWHit(x, y, 170.0f, 220.0f, 300.0f, 48.0f)) {          // YA, KELUAR
                JNIEnv* env = (JNIEnv*)SDL_AndroidGetJNIEnv();
                jobject act = (jobject)SDL_AndroidGetActivity();
                if (env && act) {
                    jclass cls = env->GetObjectClass(act);
                    jmethodID mid = cls ? env->GetMethodID(cls, "quitApp", "()V") : nullptr;
                    if (mid) env->CallVoidMethod(act, mid);
                    if (env->ExceptionCheck()) env->ExceptionClear();
                    if (cls) env->DeleteLocalRef(cls);
                    env->DeleteLocalRef(act);
                }
            } else if (hwIn.pausePressed || (hwIn.touchPressed && HWHit(x, y, 170.0f, 284.0f, 300.0f, 48.0f))) {   // TIDAK
                gHWAskQuit = false;
                AudioSystem::PlaySound("buttonup", 0.5f);
            }
            return;
        }
        if (!gHWHeroes && hwIn.touchPressed && HWHit(x, y, 450.0f, 400.0f, 170.0f, 48.0f)) {   // tombol QUIT
            gHWAskQuit = true;
            AudioSystem::PlaySound("buttondown", 0.5f);
            return;
        }
    }
#endif
""")
s = atStart(s, "RenderTitle", r"""#ifdef __ANDROID__
    if (gHWAskQuit) {
        HWPanel("KELUAR", 100.0f, 270.0f);
        FontRenderer::DrawString("Normal", "Yakin ingin keluar dari game?", 320.0f, 176.0f, Color4f::White(), 1.0f, ALIGN_CENTER);
        HWButton(220.0f, 48.0f, "YA, KELUAR", "", false);
        HWButton(284.0f, 48.0f, "TIDAK", "", true);
        return;
    }
#endif
""")
(R/G).write_text(s)


# ===== v20: tombol ARMORY di layar HEROES =====
sub(G, "static bool gHWHeroes = false;      // layar HEROES terbuka",
    "static bool gHWHeroes = false;      // layar HEROES terbuka\nstatic bool gHWFromHeroes = false;  // Armory dibuka dari HEROES")
# Armory hanya bisa dibuka kalau sudah ada simpanan setelah misi 1. mCurrentLevelIndex = misi terakhir yang selesai,
# sama seperti Armory biasa, jadi simpan otomatis dan ADVANCE tidak melompati misi.
sub(G, """        if (gHWHeroes) {
            if (hwIn.touchPressed || hwIn.pausePressed) {""", """        if (gHWHeroes) {
            if (hwIn.touchPressed && HWHit(hwIn.touchX, hwIn.touchY, 170.0f, 356.0f, 300.0f, 40.0f)) {   // tombol ARMORY
                int lv = 0, pts = 0;
                if (HWLoadProgress(lv, pts, mApp.up) && lv >= 1) {
                    mCurrentLevelIndex = lv - 1;
                    mUpgradePoints = pts;
                    gHWHeroes = false;
                    gHWFromHeroes = true;
                    mState = STATE_ARMORY;
                    AudioSystem::PlaySound("buttondown", 0.5f);
                } else {
                    AudioSystem::PlaySound("denied", 0.5f);
                }
                return;
            }
            if (hwIn.touchPressed || hwIn.pausePressed) {""")
# KEMBALI dari Armory: balik ke HEROES kalau dibuka dari sana
sub(G, """            HW_SAVE_AT(mCurrentLevelIndex + 1);
            mState = STATE_TITLE;
""", """            HW_SAVE_AT(mCurrentLevelIndex + 1);
            gHWHeroes = gHWFromHeroes;
            mState = STATE_TITLE;
""")
# Keluar dari Armory lewat jalan lain (ADVANCE) menghapus penanda
sub(G, "    if (mState != STATE_PLAYING) {\n        static float sndAcc = 0.0f;",
"""#ifdef __ANDROID__
    if (mState != STATE_TITLE && mState != STATE_ARMORY) gHWFromHeroes = false;
#endif
    if (mState != STATE_PLAYING) {
        static float sndAcc = 0.0f;""")
# Tata letak layar HEROES: panel sedikit lebih tinggi untuk tombol ARMORY
sub(G, 'HWPanel("HEROES", 70.0f, 350.0f);', 'HWPanel("HEROES", 70.0f, 370.0f);')
sub(G, 'FontRenderer::DrawString("Normal", "KETUK LAYAR UNTUK KEMBALI", 320.0f, 382.0f, { 0.6f, 0.6f, 0.6f, 1.0f }, 0.7f, ALIGN_CENTER);',
"""HWButton(356.0f, 40.0f, "ARMORY", (has && lv >= 1) ? "" : "TERKUNCI", has && lv >= 1);
        FontRenderer::DrawString("Normal", (has && lv >= 1) ? "KETUK DI LUAR TOMBOL UNTUK KEMBALI" : "SELESAIKAN MISI 1 UNTUK MEMBUKA ARMORY",
                                 320.0f, 410.0f, { 0.6f, 0.6f, 0.6f, 1.0f }, 0.6f, ALIGN_CENTER);""")

# ===== v21: power-up dijatuhkan di posisi tank + auto-aim dahulukan bom nuklir =====
# 1) Helikopter melepas power-up SEBELUM sampai di atas tank; jatuhnya melengkung mengikuti laju helikopter
#    dan mendarat di posisi tank saat dilepas. Power-up TIDAK bergeser mengejar tank.
sub("src/game/Crafts.cpp", "        if (std::abs((int)(x - dropX)) < 5 && !dropped && !b.App().noWeapons) {\n            b.DropPowerUp(x, y, vx, vy, powerUp);",
"""#ifdef __ANDROID__
        // Hitung lama jatuh dan jarak maju power-up (fisika yang sama dengan Board::UpdatePowerUps).
        double hwY = y, hwVy = vy, hwStep = 1.0, hwReach = 0.0;   // hwReach = jarak maju per 1 satuan kecepatan
        for (int i = 0; i < 600 && hwY < 435.0; ++i) {             // 435 = setinggi tank
            hwReach += hwStep;
            hwStep *= 0.99;
            hwY += hwVy;
            hwVy = std::min(hwVy + 0.07, 3.0);
        }
        const double hwT = std::max(-300.0, std::min(300.0, b.TankX()));
        const double hwAhead = (hwT - x) * (vx >= 0.0 ? 1.0 : -1.0);   // jarak tank di depan helikopter
        if (!dropped && std::abs(x) <= 300.0 && hwAhead <= std::abs(vx) * hwReach && !b.TankDead() && !b.App().noWeapons) {
            const double hwMax = std::abs(vx);
            const double hwVx = std::max(-hwMax, std::min(hwMax, (hwT - x) / hwReach));
            b.DropPowerUp(x, y, hwVx, vy, powerUp);
#else
        if (std::abs((int)(x - dropX)) < 5 && !dropped && !b.App().noWeapons) {
            b.DropPowerUp(x, y, vx, vy, powerUp);
#endif""")
# 2) Bom nuklir (FatBoy) jadi sasaran utama auto-aim.
sub("include/game/Enemies.h", "    bool behind = false;            // +0x55 drawn behind the background planes",
    "    bool behind = false;            // +0x55 drawn behind the background planes\n    bool nuke = false;              // bom nuklir: diprioritaskan auto-aim")
sub("src/game/Hazards.cpp", "        hp = 60.0;\n        points = 200;\n        frame = tilted ? 9.0 : 0.0;",
    "        nuke = true;\n        hp = 60.0;\n        points = 200;\n        frame = tilted ? 9.0 : 0.0;")
sub("include/game/Board.h", "    void SetFiring(bool on) { mFiring = on; }",
    "    void SetFiring(bool on) { mFiring = on; }\n    bool NukeTarget(double tx, double ty, double& aimX, double& aimY) const;   // bom nuklir paling rendah")
sub("src/game/Hazards.cpp", "void DropFatBoy(Board& b, int x, int y, double vx, double vy, bool mirror, bool tilted) {",
"""bool Board::NukeTarget(double tx, double ty, double& aimX, double& aimY) const {
    const Hazard* best = nullptr;
    for (const auto& h : mHazards) {
        if (!h || !h->nuke || h->dead || !h->active || !h->hittable) continue;
        if (h->x < -320.0 || h->x > 320.0 || h->y < 0.0) continue;
        if (!best || h->y > best->y) best = h.get();   // yang paling dekat ke tanah dulu
    }
    if (!best) return false;
    const double t = std::hypot(best->x - tx, best->y - ty) / 5.0;   // 5 = kecepatan peluru meriam
    aimX = best->x + best->vx * t;
    aimY = best->y + best->vy * t;
    return true;
}

void DropFatBoy(Board& b, int x, int y, double vx, double vy, bool mirror, bool tilted) {""")
sub(G, "        int ty = best ? (int)std::min(best->y, ty0 - 4.0) : (int)ty0 - 200;   // musuh darat: bidik mendatar\n",
"""        int ty = best ? (int)std::min(best->y, ty0 - 4.0) : (int)ty0 - 200;   // musuh darat: bidik mendatar
        double hwNx = 0.0, hwNy = 0.0;
        if (board.NukeTarget(tx0, ty0, hwNx, hwNy)) {   // ada bom nuklir: tembak itu dulu
            tx = (int)hwNx + 320;
            ty = (int)std::min(hwNy, ty0 - 4.0);
        }
""")

# ===== v22: perbaikan bug =====
# a) Rudal besar yang masih naik di latar (behind) tidak boleh kena perisai. Sebelumnya BaseUpdate memeriksa
#    tabrakan perisai walau rudal belum aktif: perisai berkurang dan rudalnya ikut hilang.
sub("src/game/Hazards.cpp", "    if (!b.TankDead() && b.ShieldUp() && b.HitsShield(img, (int)x, (int)y, (int)frame, 0, mirror)) {\n        int h = img ? img->GetCelHeight() : 0;",
    "    if (!behind && !b.TankDead() && b.ShieldUp() && b.HitsShield(img, (int)x, (int)y, (int)frame, 0, mirror)) {\n        int h = img ? img->GetCelHeight() : 0;")

# b) Suara menang (V_LEVELCOMPLETE) dimainkan sekali saat tank sampai di gas station.
sub("include/game/Board.h", "    int mHWReadyTick = 0;       // penghitung untuk GET READY di awal stage",
    "    int mHWReadyTick = 0;       // penghitung untuk GET READY di awal stage\n    bool mHWVictory = false;    // suara menang sudah dimainkan")
sub("src/game/Board.cpp", "        mScrollSpeed = mGasX * 0.1;\n    }\n",
"""        mScrollSpeed = mGasX * 0.1;
    }
    if (!mHWVictory && !mSurvival && mGasX < 15.0 && !mBoss && !TankDead()) {
        mHWVictory = true;
        AudioSystem::PlaySoundId(SND_V_LEVELCOMPLETE, 0);   // tank sampai di gas station
    }
""")

# c) Suara narator (game over, get ready, menang, dll) tidak boleh dobel atau tumpang tindih.
#    Satu narator pada satu waktu; suara yang sama tidak diulang dalam 3 detik.
sub("src/platform/AudioSystem.cpp", "    int channel = Mix_PlayChannel(-1, chunk, 0);\n    if (channel >= 0) ApplyPan(channel, pan);",
"""#ifdef __ANDROID__
    static int hwVoiceCh = -1, hwLastVoice = -1;
    static Uint32 hwLastVoiceMs = 0;
    const bool hwVoice = (id >= SND_V_ATOMICTANK && id <= SND_V_WAFFLE);
    if (hwVoice) {
        const Uint32 now = SDL_GetTicks();
        if (id == hwLastVoice && now - hwLastVoiceMs < 3000) return;
        if (hwVoiceCh >= 0 && Mix_Playing(hwVoiceCh)) Mix_HaltChannel(hwVoiceCh);
        hwLastVoice = id;
        hwLastVoiceMs = now;
    }
#endif
    int channel = Mix_PlayChannel(-1, chunk, 0);
#ifdef __ANDROID__
    if (hwVoice) hwVoiceCh = channel;
#endif
    if (channel >= 0) ApplyPan(channel, pan);""")

# d) Awal stage: hentikan semua suara sisa dari sesi sebelumnya (mis. suara game over yang masih berjalan).
sub("src/core/GameEngine.cpp", "    mTickAccum = 0.0f;\n    mLevelEndTimer = 0;\n",
"""    mTickAccum = 0.0f;
    mLevelEndTimer = 0;
#ifdef __ANDROID__
    Mix_HaltChannel(-1);
#endif
""")
# e) Suara game over hanya satu kali (Board sudah memainkannya saat hitung mundur dimulai).
sub("src/core/GameEngine.cpp", "        AudioSystem::PlaySoundId(SND_V_GAMEOVER);\n        mState = STATE_GAMEOVER;",
"""#ifndef __ANDROID__
        AudioSystem::PlaySoundId(SND_V_GAMEOVER);
#endif
        mState = STATE_GAMEOVER;""")

sub("src/platform/AudioSystem.cpp", '#include "Vfs.h"', '#include "Vfs.h"\n#ifdef __ANDROID__\n#include <SDL2/SDL.h>\n#endif')

# f) peta misi: SDL_image untuk membaca bentuk wilayah
sub(G, "#include <SDL2/SDL_mixer.h>", "#include <SDL2/SDL_mixer.h>\n#include <SDL2/SDL_image.h>\n#include <cctype>")

# Susun proyek Android
for name in ("SDL", "SDL_image", "SDL_mixer"):
    if name != "SDL": shutil.copytree(name, J/name)
shutil.copytree("SDL", J/"SDL2", ignore=shutil.ignore_patterns("android-project", ".git"))
(J/"inc/SDL2").mkdir(parents=True)
for h in glob.glob("SDL/include/*.h") + ["SDL_image/include/SDL_image.h", "SDL_mixer/include/SDL_mixer.h"]:
    shutil.copy(h, J/"inc/SDL2")
shutil.copytree(R/"src", J/"src/src"); shutil.copytree(R/"include", J/"src/include")
shutil.copytree(R/"3rdparty/tinyxml2", J/"src/tinyxml2")
(J/"src/Android.mk").write_text("""LOCAL_PATH := $(call my-dir)
include $(CLEAR_VARS)
LOCAL_MODULE := main
LOCAL_C_INCLUDES := $(LOCAL_PATH)/include $(LOCAL_PATH)/src $(LOCAL_PATH)/tinyxml2 $(LOCAL_PATH)/../inc
LOCAL_SRC_FILES := $(patsubst $(LOCAL_PATH)/%,%,$(wildcard $(LOCAL_PATH)/src/*.cpp $(LOCAL_PATH)/src/*/*.cpp)) tinyxml2/tinyxml2.cpp
LOCAL_CPPFLAGS := -std=c++17 -fexceptions
LOCAL_SHARED_LIBRARIES := SDL2 SDL2_image SDL2_mixer
LOCAL_LDLIBS := -lGLESv1_CM -llog
include $(BUILD_SHARED_LIBRARY)
""")
sub(J/"Application.mk", "# APP_STL := c++_shared", "APP_STL := c++_shared")
sub(A/"app/build.gradle", "minSdkVersion 19", "minSdkVersion 30")
sub(A/"app/build.gradle", "'armeabi-v7a', 'arm64-v8a', 'x86', 'x86_64'", "'arm64-v8a'", 9)

(A/"app/src/main/java/org/libsdl/app/HWActivity.java").write_text("""package org.libsdl.app;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.os.Environment;
import android.provider.Settings;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.view.WindowManager;
import android.view.ViewGroup;
import android.widget.ImageView;
import android.os.Handler;
import android.os.Looper;
public class HWActivity extends SDLActivity {
    @Override protected String[] getLibraries() {
        return new String[] {"SDL2", "SDL2_image", "SDL2_mixer", "main"};
    }
    private boolean asked = false;
    // Sembunyikan bilah status dan tombol navigasi (geser dari tepi untuk memunculkan sementara).
    private void hideBars() {
        try {
            getWindow().setDecorFitsSystemWindows(false);
            WindowManager.LayoutParams lp = getWindow().getAttributes();
            lp.layoutInDisplayCutoutMode = WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_ALWAYS;
            getWindow().setAttributes(lp);
            WindowInsetsController c = getWindow().getInsetsController();
            if (c != null) {
                c.hide(WindowInsets.Type.systemBars());
                c.setSystemBarsBehavior(WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE);
            }
        } catch (Throwable e) { }
    }
    @Override public void onWindowFocusChanged(boolean hasFocus) {
        super.onWindowFocusChanged(hasFocus);
        if (hasFocus) hideBars();
    }
    @Override protected void onCreate(Bundle b) {
        boolean need = !Environment.isExternalStorageManager();
        if (need) {
            // Beri tahu kode native supaya menunggu izin, bukan langsung gagal.
            try { android.system.Os.setenv("HW_NEEDPERM", "1", true); } catch (Exception e) { }
        }
        super.onCreate(b);
        hideBars();
        try {
            int rid = getResources().getIdentifier("loading_bg", "drawable", getPackageName());
            if (rid != 0) {
                ImageView iv = new ImageView(this);
                iv.setImageResource(rid);
                iv.setScaleType(ImageView.ScaleType.CENTER_CROP);
                iv.setBackgroundColor(0xFF000000);
                // Gambar di lapisan bawah, loading bar di depannya.
                android.widget.FrameLayout box = new android.widget.FrameLayout(this);
                box.addView(iv, new ViewGroup.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
                box.addView(makeBar(), new ViewGroup.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
                loadingView = box;
                addContentView(box, new ViewGroup.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
                // Pengaman: tutup layar loading setelah 60 detik walau sinyal dari game tidak datang.
                new Handler(Looper.getMainLooper()).postDelayed(new Runnable() { public void run() { hideLoading(); } }, 60000);
            }
        } catch (Throwable e) { }
        if (need) {
            asked = true;
            startActivity(new Intent(Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION,
                Uri.parse("package:" + getPackageName())));
        }
    }
    private android.view.View loadingView;
    // Dipanggil dari kode native begitu game siap menampilkan frame pertama.
    public void hideLoading() {
        runOnUiThread(new Runnable() { public void run() {
            final android.view.View v = loadingView;
            if (v == null) return;
            loadingView = null;
            long now = android.os.SystemClock.uptimeMillis();
            barDoneAt = Math.max(now, barStart + 1500);   // tampil minimal 1,5 detik
            v.animate().alpha(0f).setStartDelay(barDoneAt - now + 350).setDuration(350).withEndAction(new Runnable() { public void run() {
                try { ((ViewGroup) v.getParent()).removeView(v); } catch (Throwable e) { }
            } }).start();
        } });
    }
    private long barStart = 0, barDoneAt = 0;
    // Loading bar: naik pelan sampai 92%, lalu penuh begitu game siap.
    private android.view.View makeBar() {
        barStart = android.os.SystemClock.uptimeMillis();
        return new android.view.View(this) {
            private final android.graphics.Paint paint = new android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG);
            private final android.graphics.RectF r = new android.graphics.RectF();
            @Override protected void onDraw(android.graphics.Canvas c) {
                long now = android.os.SystemClock.uptimeMillis();
                long until = (barDoneAt > 0 && now > barDoneAt) ? barDoneAt : now;
                float pc = 92f * (1f - (float) Math.exp(-(until - barStart) / 1500.0));
                if (barDoneAt > 0 && now > barDoneAt) pc += (100f - pc) * Math.min(1f, (now - barDoneAt) / 300f);
                float w = getWidth(), h = getHeight();
                float left = w * 0.22f, right = w * 0.78f, top = h * 0.928f, bottom = h * 0.972f, rad = (bottom - top) / 2f;
                paint.setStyle(android.graphics.Paint.Style.FILL);
                paint.setColor(0xCC000000);
                r.set(left, top, right, bottom);
                c.drawRoundRect(r, rad, rad, paint);
                paint.setColor(0xFFFF9D0A);
                r.set(left + 4, top + 4, left + 4 + (right - left - 8) * pc / 100f, bottom - 4);
                c.drawRoundRect(r, rad, rad, paint);
                paint.setStyle(android.graphics.Paint.Style.STROKE);
                paint.setStrokeWidth(3f);
                paint.setColor(0xFFFFD84A);
                r.set(left, top, right, bottom);
                c.drawRoundRect(r, rad, rad, paint);
                paint.setStyle(android.graphics.Paint.Style.FILL);
                paint.setColor(0xFFFFFFFF);
                paint.setFakeBoldText(true);
                paint.setTextAlign(android.graphics.Paint.Align.CENTER);
                paint.setTextSize((bottom - top) * 0.62f);
                paint.setShadowLayer(4f, 0f, 2f, 0xFF000000);
                c.drawText("MEMUAT " + Math.round(pc) + "%", w / 2f, (top + bottom) / 2f - (paint.ascent() + paint.descent()) / 2f, paint);
                paint.clearShadowLayer();
                if (isAttachedToWindow()) postInvalidateOnAnimation();
            }
        };
    }
    @Override protected void onResume() {
        super.onResume();
        hideBars();
        // Izin baru aktif: mulai ulang proses supaya game bisa membaca /sdcard.
        if (asked && Environment.isExternalStorageManager()) {
            asked = false;
            Intent i = getPackageManager().getLaunchIntentForPackage(getPackageName());
            i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TASK);
            startActivity(i);
            Runtime.getRuntime().exit(0);
        }
    }
}
""")
# Java: menutup aplikasi (dipanggil dari tombol YA, KELUAR)
sub(A/"app/src/main/java/org/libsdl/app/HWActivity.java", "    private android.view.View loadingView;\n",
"""    public void quitApp() {
        runOnUiThread(new Runnable() { public void run() {
            finishAndRemoveTask();
            Runtime.getRuntime().exit(0);
        } });
    }
    private android.view.View loadingView;
""")
m = A/"app/src/main/AndroidManifest.xml"
sub(m, 'android:name="SDLActivity"', 'android:name="HWActivity"')
sub(m, "<application", '<uses-permission android:name="android.permission.MANAGE_EXTERNAL_STORAGE" />\n    <application')
sub(A/"app/src/main/res/values/strings.xml", ">Game<", ">Heavy Weapon<")

# Latar layar loading: loading.jpg (di akar repo, 2400x1080)
_ld = A/"app/src/main/res/drawable-nodpi"
_ld.mkdir(parents=True, exist_ok=True)
shutil.copy("loading.jpg", _ld/"loading_bg.jpg")

# Ikon aplikasi: pakai icon.png (di akar repo) untuk semua ukuran
for d in glob.glob(str(A/"app/src/main/res/mipmap-*")):
    shutil.copy("icon.png", pathlib.Path(d)/"ic_launcher.png")

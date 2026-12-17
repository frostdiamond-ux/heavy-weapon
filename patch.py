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
# Ketuk jari kedua = nuke
sub(f, "                sState.touchPressed = true;\n            }", """                sState.touchPressed = true;
#ifdef __ANDROID__
                if (!known && sNumFingers == 2) sMouseRightPulse = true;
#endif
            }""")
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
sub("src/platform/AudioSystem.cpp", 'if (ext == ".mo3") {', 'if (ext == ".mo3" && !Vfs::Exists(path.substr(0, path.size() - 4) + ".ogg")) {')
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

namespace HeavyWeapon {

struct TouchBtn { float x, y, w, h; const char* label; };

// Koordinat logis 640x480.
inline const TouchBtn* TouchBtns(int& n) {
    static const TouchBtn b[] = {
        { 584.0f, 296.0f, 50.0f, 50.0f, "NUKE" },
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

inline void DrawTouchButtons() {
    int n = 0;
    const TouchBtn* b = TouchBtns(n);
    for (int i = 0; i < n; ++i) {
        Renderer::DrawFillRect(b[i].x, b[i].y, b[i].w, b[i].h, { 0.0f, 0.0f, 0.0f, 0.45f });
        Renderer::DrawRect(b[i].x, b[i].y, b[i].w, b[i].h, { 1.0f, 1.0f, 1.0f, 0.85f });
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
            if (c->x < -320.0 || c->x > 320.0 || c->y < 40.0 || c->y > ty0 - 10.0) continue;
            double d = std::hypot(c->x - tx0, c->y - ty0);
            if (d < bd) { bd = d; best = c.get(); }
        }
        int tx = best ? (int)best->x + 320 : (int)tx0 + 320;
        int ty = best ? (int)best->y : (int)ty0 - 200;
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

sub("src/core/GameEngine.cpp", "    (void)dt;\n    const InputState& input = InputManager::GetState();\n    if (input.musicTogglePressed ||", """    (void)dt;
    const InputState& input = InputManager::GetState();
#ifdef __ANDROID__
    if (input.pausePressed) { mState = STATE_PLAYING; return; }
    if (input.touchPressed) {
        if (InRect(input.touchX, input.touchY, 140.0f, 170.0f, 360.0f, 52.0f)) { mState = STATE_PLAYING; return; }
        if (InRect(input.touchX, input.touchY, 140.0f, 236.0f, 360.0f, 52.0f)) { ToggleMusic(); return; }
        if (InRect(input.touchX, input.touchY, 140.0f, 302.0f, 360.0f, 52.0f)) {
            mState = STATE_TITLE;
            AudioSystem::PlayMusic("Music/LoveTheme.ogg");
            return;
        }
    }
    return;
#endif
    if (input.musicTogglePressed ||""")

sub("src/core/GameEngine.cpp", "void GameEngine::RenderPaused() {\n", """void GameEngine::RenderPaused() {
#ifdef __ANDROID__
    Renderer::DrawFillRect(0.0f, 0.0f, (float)SCREEN_WIDTH, (float)SCREEN_HEIGHT, { 0.0f, 0.0f, 0.0f, 1.0f });
    FontRenderer::DrawString("RubberStampLET42", "JEDA", SCREEN_WIDTH * 0.5f, 100.0f, { 1.0f, 1.0f, 1.0f, 1.0f }, 1.0f, ALIGN_CENTER);
    const std::string labels[3] = { "LANJUT", MusicLabel(), "KE MENU UTAMA" };
    const float ys[3] = { 170.0f, 236.0f, 302.0f };
    for (int i = 0; i < 3; ++i) {
        Renderer::DrawFillRect(140.0f, ys[i], 360.0f, 52.0f, { 0.15f, 0.12f, 0.02f, 0.85f });
        Renderer::DrawRect(140.0f, ys[i], 360.0f, 52.0f, { 1.0f, 0.8f, 0.2f, 0.95f });
        FontRenderer::DrawString("RubberStampLET20", labels[i], SCREEN_WIDTH * 0.5f, ys[i] + 9.0f, { 1.0f, 1.0f, 1.0f, 1.0f }, 1.0f, ALIGN_CENTER);
    }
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
        { "KETUK 2 JARI",   "NUKE CEPAT" },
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
    section("LAYAR SENTUH (MODE: MENU OPSI)");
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

# Layar peta misi: wilayah berdenyut, bingkai maprect dan titik mappointer beranimasi,
# misi yang sudah selesai berwarna hijau, teks briefing rapi (baris baru dihormati).
sub(G, "void GameEngine::RenderMissionSelect() {\n", r"""void GameEngine::RenderMissionSelect() {
#ifdef __ANDROID__
    {
    // x, y pojok kiri atas gambar wilayah (missionN.png), lalu titik tengah di dalam wilayah.
    static const int kTerr[10][4] = {
        {  13,  20, 131,  75 }, {   7, 207,  80, 280 }, { 121, 143, 189, 209 }, { 114, 234, 203, 336 },
        { 254, 113, 329, 164 }, { 246,  34, 390,  87 }, { 439,  75, 516, 154 }, { 306, 192, 403, 280 },
        { 396, 248, 532, 328 }, { 251, 349, 301, 418 },
    };
    const float tSec = (float)SDL_GetTicks() * 0.001f;
    const float pulse = 0.5f + 0.5f * std::sin(tSec * 4.0f);
    Renderer::DrawTexture(TextureManager::Get("map"), 0.0f, 0.0f);

    const int cur = std::min(std::max(mCurrentLevelIndex, 0), 9);
    for (int i = 0; i < 10; ++i) {
        Texture* t = TextureManager::Get("mission" + std::to_string(i + 1));
        if (!t) continue;
        if (i < cur) {
            Renderer::SetColor({ 0.1f, 0.9f, 0.2f, 0.22f });          // sudah selesai
            Renderer::DrawTexture(t, (float)kTerr[i][0], (float)kTerr[i][1]);
        } else if (i == cur) {
            Renderer::SetColor({ 1.0f, 0.15f, 0.1f, 0.25f + 0.40f * pulse });   // misi sekarang berdenyut
            Renderer::DrawTexture(t, (float)kTerr[i][0], (float)kTerr[i][1]);
        }
    }
    Renderer::SetColor(Color4f::White());
    {
        const float cx = (float)kTerr[cur][2], cy = (float)kTerr[cur][3];
        if (Texture* rect = TextureManager::Get("maprect")) {
            int frame = (int)(tSec * 8.0f) % 4;                        // 4 frame, 8 fps
            Renderer::DrawCel(rect, frame, 0, cx, cy, true);
        }
        if (Texture* dot = TextureManager::Get("mappointer")) {
            Renderer::SetColor({ 1.0f, 1.0f, 1.0f, 0.4f + 0.6f * pulse });
            Renderer::DrawCel(dot, 0, 0, cx, cy, true);
            Renderer::SetColor(Color4f::White());
        }
    }

    const float panelX = 40.0f, panelW = 560.0f, panelH = 156.0f;
    const float panelY = (kTerr[cur][3] > 250) ? 12.0f : 312.0f;     // panel pindah ke atas kalau wilayah ada di bawah
    Renderer::DrawFillRect(panelX, panelY, panelW, panelH, { 0.0f, 0.0f, 0.0f, 0.78f });
    Renderer::DrawRect(panelX, panelY, panelW, panelH, { 0.85f, 0.85f, 0.85f, 0.9f });
    if (mCurrentLevelIndex < (int)mLevels.size()) {
        const LevelDef& level = mLevels[mCurrentLevelIndex];
        std::string title = "MISI " + std::to_string(mCurrentLevelIndex + 1) + ": " + level.name;
        FontRenderer::DrawString("RubberStampLET20", title, panelX + 14.0f, panelY + 8.0f, { 1.0f, 0.85f, 0.2f, 1.0f });
        if (!level.intelList.empty()) {
            const float sc = 0.8f;
            const float maxW = panelW - 28.0f;
            const float lineH = FontRenderer::GetStringHeight("Normal", sc) + 1.0f;
            float lineY = panelY + 40.0f;
            std::istringstream paras(level.intelList[0].text);
            std::string para;
            while (std::getline(paras, para)) {
                if (!para.empty() && para.back() == '\r') para.pop_back();
                if (para.empty()) { lineY += 6.0f; continue; }
                std::istringstream words(para);
                std::string word, line;
                while (words >> word) {
                    std::string cand = line.empty() ? word : line + " " + word;
                    if (!line.empty() && FontRenderer::GetStringWidth("Normal", cand, sc) > maxW) {
                        if (lineY < panelY + panelH - 26.0f)
                            FontRenderer::DrawString("Normal", line, panelX + 14.0f, lineY, Color4f::White(), sc);
                        lineY += lineH;
                        line = word;
                    } else {
                        line = cand;
                    }
                }
                if (!line.empty() && lineY < panelY + panelH - 26.0f)
                    FontRenderer::DrawString("Normal", line, panelX + 14.0f, lineY, Color4f::White(), sc);
                lineY += lineH;
            }
        }
    }
    FontRenderer::DrawString("Normal", "KETUK LAYAR UNTUK MULAI", SCREEN_WIDTH * 0.5f, panelY + panelH - 24.0f,
                             { 0.6f, 1.0f, 0.6f, 0.6f + 0.4f * pulse }, 1.0f, ALIGN_CENTER);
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
                ty = (int)std::min(input.touchY, (float)(ty0 - 10.0));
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
public class HWActivity extends SDLActivity {
    @Override protected String[] getLibraries() {
        return new String[] {"SDL2", "SDL2_image", "SDL2_mixer", "main"};
    }
    private boolean asked = false;
    @Override protected void onCreate(Bundle b) {
        boolean need = !Environment.isExternalStorageManager();
        if (need) {
            // Beri tahu kode native supaya menunggu izin, bukan langsung gagal.
            try { android.system.Os.setenv("HW_NEEDPERM", "1", true); } catch (Exception e) { }
        }
        super.onCreate(b);
        if (need) {
            asked = true;
            startActivity(new Intent(Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION,
                Uri.parse("package:" + getPackageName())));
        }
    }
    @Override protected void onResume() {
        super.onResume();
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
m = A/"app/src/main/AndroidManifest.xml"
sub(m, 'android:name="SDLActivity"', 'android:name="HWActivity"')
sub(m, "<application", '<uses-permission android:name="android.permission.MANAGE_EXTERNAL_STORAGE" />\n    <application')
sub(A/"app/src/main/res/values/strings.xml", ">Game<", ">Heavy Weapon<")

# Ikon aplikasi: pakai icon.png (di akar repo) untuk semua ukuran
for d in glob.glob(str(A/"app/src/main/res/mipmap-*")):
    shutil.copy("icon.png", pathlib.Path(d)/"ic_launcher.png")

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
                  << " layar=" << dw << "x" << dh << std::endl;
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

//go:build windows

package main

import (
	"bytes"
	_ "embed"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"syscall"
	"time"
	"unsafe"
)

const version = "1.0.0"

var logPath string

// logf appends one line to %LOCALAPPDATA%\PitchLabF5\launch.log (diagnostics only, no personal data).
func logf(format string, a ...any) {
	if logPath == "" {
		return
	}
	if st, err := os.Stat(logPath); err == nil && st.Size() > 256*1024 {
		os.Rename(logPath, logPath+".old")
	}
	f, err := os.OpenFile(logPath, os.O_CREATE|os.O_APPEND|os.O_WRONLY, 0600)
	if err != nil {
		return
	}
	fmt.Fprintf(f, "%s pid=%d %s\r\n", time.Now().Format("2006-01-02 15:04:05.000"), os.Getpid(), fmt.Sprintf(format, a...))
	f.Close()
}

func quoteArgs(args []string) string {
	q := make([]string, len(args))
	for i, a := range args {
		q[i] = syscall.EscapeArg(a)
	}
	return strings.Join(q, " ")
}

//go:embed index.html
var page []byte

func ptr(s string) *uint16 { p, _ := syscall.UTF16PtrFromString(s); return p }

func message(text string, icon uintptr) {
	syscall.NewLazyDLL("user32.dll").NewProc("MessageBoxW").Call(0,
		uintptr(unsafe.Pointer(ptr(text))), uintptr(unsafe.Pointer(ptr("PitchLab"))), icon)
}

func fail(text string) {
	logf("error: %s; launcher exit code 1", text)
	message(text, 0x10) // MB_ICONERROR
	os.Exit(1)
}

// appPath reads "App Paths" registry entries (HKCU, then HKLM).
func appPath(exe string) []string {
	var out []string
	for _, root := range []syscall.Handle{syscall.HKEY_CURRENT_USER, syscall.HKEY_LOCAL_MACHINE} {
		var k syscall.Handle
		if syscall.RegOpenKeyEx(root, ptr(`SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\`+exe), 0, syscall.KEY_READ, &k) != nil {
			continue
		}
		var typ, n uint32
		if syscall.RegQueryValueEx(k, nil, nil, &typ, nil, &n) == nil && n > 0 && n < 4096 {
			buf := make([]uint16, n/2+1)
			if syscall.RegQueryValueEx(k, nil, nil, &typ, (*byte)(unsafe.Pointer(&buf[0])), &n) == nil {
				out = append(out, syscall.UTF16ToString(buf))
			}
		}
		syscall.RegCloseKey(k)
	}
	return out
}

func main() {
	local := os.Getenv("LOCALAPPDATA")
	if local == "" {
		fail("Не знайдено папку LOCALAPPDATA. Курс не відкрито.")
	}
	pageDir, pagePath, profileDir, marker := Layout(local)
	if os.MkdirAll(filepath.Dir(pageDir), 0700) == nil {
		logPath = filepath.Join(filepath.Dir(pageDir), "launch.log")
	}
	self, _ := os.Executable()
	logf("start PitchLab launcher %s exe=%q", version, self)
	if os.MkdirAll(pageDir, 0700) != nil || os.MkdirAll(profileDir, 0700) != nil {
		fail("Не вдалося створити папку курсу в LOCALAPPDATA. Перевірте права доступу.")
	}
	if old, err := os.ReadFile(pagePath); err != nil || !bytes.Equal(old, page) {
		if os.WriteFile(pagePath+".tmp", page, 0600) != nil || os.Rename(pagePath+".tmp", pagePath) != nil {
			fail("Не вдалося записати файл курсу. Перевірте вільне місце і права доступу.")
		}
	}
	env := map[string]string{
		"ProgramFiles":      os.Getenv("ProgramFiles"),
		"ProgramFiles(x86)": os.Getenv("ProgramFiles(x86)"),
		"LOCALAPPDATA":      local,
	}
	reg := append(appPath("msedge.exe"), appPath("chrome.exe")...)
	browser := ""
	for _, c := range BrowserCandidates(env, reg) {
		if st, err := os.Stat(c); err == nil && !st.IsDir() {
			browser = c
			break
		}
	}
	if browser == "" {
		fail("Не знайдено Microsoft Edge або Google Chrome. PitchLab відкривається в окремому профілі одного з цих браузерів, щоб роботи не змішувалися з іншими даними. Встановіть Edge або Chrome і запустіть програму знову.")
	}
	if _, err := os.Stat(marker); err != nil {
		message("PitchLab тепер зберігає роботи в окремому профілі цього облікового запису Windows.\n\n"+
			"Якщо ви користувалися попередньою версією (RC7 або раніше), її роботи лишилися у вашому звичайному браузері. "+
			"Щоб перенести їх: відкрийте попередню версію, у «Портфоліо» завантажте резервну копію, потім у цій версії виберіть «Відновити з резервної копії».", 0x40)
		os.WriteFile(marker, []byte("1"), 0600)
	}
	args := AppArgs(profileDir, pagePath)
	logf("browser=%q args=%s", browser, quoteArgs(args))
	cmd := exec.Command(browser, args...)
	started := time.Now()
	if err := cmd.Start(); err != nil {
		logf("browser start failed: %v", err)
		fail("Не вдалося запустити браузер для курсу.")
	}
	logf("browser started pid=%d", cmd.Process.Pid)
	// Stay alive (hidden, no window) until the browser process ends, then record its exit code.
	// If another PitchLab window is already open, the new browser process hands the request over and ends quickly.
	err := cmd.Wait()
	code := -1
	if cmd.ProcessState != nil {
		code = cmd.ProcessState.ExitCode()
	}
	logf("browser pid=%d ended after %s exit code=%d err=%v; launcher exit code 0", cmd.Process.Pid, time.Since(started).Round(time.Millisecond), code, err)
}

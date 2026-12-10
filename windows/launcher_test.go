package main

import (
	"strings"
	"testing"
)

func TestFileURLWindowsPath(t *testing.T) {
	got := FileURL(`C:\Users\Олена Ч\AppData\Local\PitchLabF5\App\index.html`)
	want := "file:///C:/Users/%D0%9E%D0%BB%D0%B5%D0%BD%D0%B0%20%D0%A7/AppData/Local/PitchLabF5/App/index.html"
	if got != want {
		t.Fatalf("got %s want %s", got, want)
	}
}

func TestFileURLSpecialChars(t *testing.T) {
	got := FileURL(`D:\a#b%c?d\index.html`)
	if !strings.HasPrefix(got, "file:///D:/a%23b%25c%3Fd/") {
		t.Fatalf("unsafe characters not escaped: %s", got)
	}
}

func TestAppArgsUseDedicatedProfile(t *testing.T) {
	args := AppArgs(`C:\L\PitchLabF5\Profile`, `C:\L\PitchLabF5\App\index.html`)
	joined := strings.Join(args, " ")
	for _, want := range []string{"--user-data-dir=C:\\L\\PitchLabF5\\Profile", "--app=file:///C:/L/PitchLabF5/App/index.html", "--no-first-run"} {
		if !strings.Contains(joined, want) {
			t.Fatalf("missing %q in %v", want, args)
		}
	}
}

func TestLayoutStable(t *testing.T) {
	pd, pp, prof, mk := Layout(`C:\L`)
	if pd != `C:\L/PitchLabF5/App` && pd != `C:\L\PitchLabF5\App` {
		t.Fatalf("page dir %s", pd)
	}
	if !strings.HasSuffix(pp, "index.html") || !strings.HasSuffix(prof, "Profile") || !strings.HasSuffix(mk, "isolated-profile-v1") {
		t.Fatalf("layout %s %s %s", pp, prof, mk)
	}
}

func TestBrowserCandidatesOrderAndDedup(t *testing.T) {
	env := map[string]string{"ProgramFiles": `C:\PF`, "ProgramFiles(x86)": `C:\PF86`, "LOCALAPPDATA": `C:\L`}
	c := BrowserCandidates(env, []string{`C:\PF86/Microsoft/Edge/Application/msedge.exe`})
	if len(c) == 0 || !strings.Contains(strings.ToLower(c[0]), "msedge") {
		t.Fatalf("Edge from registry must be first: %v", c)
	}
	seen := map[string]bool{}
	for _, x := range c {
		if seen[strings.ToLower(x)] {
			t.Fatalf("duplicate %s", x)
		}
		seen[strings.ToLower(x)] = true
	}
	hasChrome := false
	for _, x := range c {
		if strings.HasSuffix(x, "chrome.exe") {
			hasChrome = true
		}
	}
	if !hasChrome {
		t.Fatalf("Chrome fallback missing: %v", c)
	}
}


package main

// Platform-independent launcher logic (unit-tested on any OS).
//
// Data isolation: the course is opened in a dedicated Chromium browser profile
// (--user-data-dir under %LOCALAPPDATA%\PitchLabF5\Profile) as an app window.
// localStorage of this profile is not shared with the user's normal browser
// profile, with other local HTML files opened elsewhere, or with other users of
// the computer (each Windows account has its own %LOCALAPPDATA%).

import (
	"net/url"
	"path/filepath"
	"strings"
)

const appFolder = "PitchLabF5"

// Layout returns the stable locations used by the launcher.
func Layout(localAppData string) (pageDir, pagePath, profileDir, markerPath string) {
	root := filepath.Join(localAppData, appFolder)
	pageDir = filepath.Join(root, "App")
	pagePath = filepath.Join(pageDir, "index.html")
	profileDir = filepath.Join(root, "Profile")
	markerPath = filepath.Join(root, "isolated-profile-v1")
	return
}

// FileURL converts an absolute Windows or POSIX path to a file:// URL.
func FileURL(path string) string {
	p := strings.ReplaceAll(path, `\`, "/")
	if len(p) >= 2 && p[1] == ':' { // C:/...
		p = "/" + p
	}
	u := url.URL{Scheme: "file", Path: p}
	return u.String()
}

// AppArgs are the command-line arguments for an isolated app window.
func AppArgs(profileDir, pagePath string) []string {
	return []string{
		"--user-data-dir=" + profileDir,
		"--no-first-run",
		"--no-default-browser-check",
		"--disable-sync",
		"--app=" + FileURL(pagePath),
	}
}

// BrowserCandidates lists Chromium browsers to try, in order (Edge ships with Windows 10/11).
// env maps environment variable names to values; registry holds App Paths results (may be empty).
func BrowserCandidates(env map[string]string, registry []string) []string {
	var out []string
	seen := map[string]bool{}
	add := func(p string) {
		if p == "" {
			return
		}
		k := strings.ToLower(p)
		if !seen[k] {
			seen[k] = true
			out = append(out, p)
		}
	}
	for _, r := range registry {
		add(r)
	}
	for _, base := range []string{env["ProgramFiles(x86)"], env["ProgramFiles"], env["LOCALAPPDATA"]} {
		if base == "" {
			continue
		}
		add(filepath.Join(base, "Microsoft", "Edge", "Application", "msedge.exe"))
	}
	for _, base := range []string{env["ProgramFiles"], env["ProgramFiles(x86)"], env["LOCALAPPDATA"]} {
		if base == "" {
			continue
		}
		add(filepath.Join(base, "Google", "Chrome", "Application", "chrome.exe"))
	}
	return out
}


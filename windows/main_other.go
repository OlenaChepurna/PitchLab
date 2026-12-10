//go:build !windows

package main

import "fmt"

// The launcher is Windows-only; this stub lets `go test` and `go vet` run on other systems.
func main() { fmt.Println("PitchLab launcher: Windows only") }

package main

import (
	"encoding/json"
	"flag"
	"fmt"
	"math"
	"math/rand"
	"os"
	"strconv"
	"sync"
	"time"

	"github.com/fogleman/fauxgl"
	"github.com/fogleman/pack3d/pack3d"
)

const (
	bvhDetail           = 8
	annealingIterations = 2000000
)

type placement struct {
	InputIndex int         `json:"input_index"`
	Input      string      `json:"input"`
	Rotation   int         `json:"rotation"`
	Matrix     [12]float64 `json:"matrix"`
}

type result struct {
	Seed             int64       `json:"seed"`
	Seconds          float64     `json:"seconds"`
	ElapsedSeconds   float64     `json:"elapsed_seconds"`
	PreparationSecs  float64     `json:"preparation_seconds"`
	BestFoundSeconds float64     `json:"best_found_seconds"`
	Energy           float64     `json:"energy"`
	BoxVolume        float64     `json:"box_volume"`
	PackRuns         int         `json:"completed_pack_runs"`
	Improvements     int         `json:"improvements"`
	Placements       []placement `json:"placements"`
}

func main() {
	seconds := flag.Float64("t", 60, "wall-clock budget in seconds, including loading")
	seed := flag.Int64("seed", 0, "random seed")
	out := flag.String("o", "result.json", "result path")
	tracePath := flag.String("trace", "trace.csv", "improvement trace path")
	flag.Parse()

	start := time.Now()
	rand.Seed(*seed)

	model := pack3d.NewModel()
	var inputs []string
	var centers []fauxgl.Vector
	count := 1
	var totalVolume float64
	for _, arg := range flag.Args() {
		if n, err := strconv.ParseInt(arg, 0, 0); err == nil {
			count = int(n)
			continue
		}
		mesh, err := fauxgl.LoadMesh(arg)
		if err != nil {
			panic(err)
		}
		totalVolume += mesh.BoundingBox().Volume()
		center := mesh.BoundingBox().Center()
		mesh.Center()
		model.Add(mesh, bvhDetail, count)
		for i := 0; i < count; i++ {
			inputs = append(inputs, arg)
			centers = append(centers, center)
		}
	}
	side := math.Pow(totalVolume, 1.0/3)
	model.Deviation = side / 32
	preparation := time.Since(start).Seconds()

	trace, err := os.Create(*tracePath)
	if err != nil {
		panic(err)
	}
	fmt.Fprintln(trace, "seconds,energy,box_volume")

	var mu sync.Mutex
	var best *pack3d.Model
	bestEnergy := math.Inf(1)
	bestAt := 0.0
	improvements := 0
	packRuns := 0
	callback := func(a pack3d.Annealable) {
		m := a.(*pack3d.Model)
		e := m.Energy()
		mu.Lock()
		defer mu.Unlock()
		if e < bestEnergy {
			bestEnergy = e
			best = m.Copy().(*pack3d.Model)
			bestAt = time.Since(start).Seconds()
			improvements++
			fmt.Fprintf(trace, "%.3f,%.9f,%.9g\n", bestAt, e, best.Volume())
		}
	}

	go func() {
		for {
			model = model.Pack(annealingIterations, callback)
			mu.Lock()
			packRuns++
			mu.Unlock()
			model.Reset()
		}
	}()

	deadline := time.Duration(*seconds * float64(time.Second))
	time.Sleep(deadline - time.Since(start))

	mu.Lock()
	r := result{Seed: *seed, Seconds: *seconds, ElapsedSeconds: time.Since(start).Seconds(),
		PreparationSecs: preparation, BestFoundSeconds: bestAt, Energy: bestEnergy,
		PackRuns: packRuns, Improvements: improvements}
	if best != nil {
		r.BoxVolume = best.Volume()
		for i, item := range best.Items {
			m := item.Matrix()
			x := m.MulDirection(fauxgl.Vector{X: 1})
			y := m.MulDirection(fauxgl.Vector{Y: 1})
			z := m.MulDirection(fauxgl.Vector{Z: 1})
			t := m.MulPosition(centers[i].Negate())
			r.Placements = append(r.Placements, placement{InputIndex: i, Input: inputs[i], Rotation: item.Rotation,
				Matrix: [12]float64{x.X, y.X, z.X, t.X, x.Y, y.Y, z.Y, t.Y, x.Z, y.Z, z.Z, t.Z}})
		}
	}
	trace.Close()
	data, _ := json.MarshalIndent(r, "", "  ")
	if err := os.WriteFile(*out, data, 0o644); err != nil {
		panic(err)
	}
	if best == nil {
		os.Exit(2)
	}
	os.Exit(0)
}

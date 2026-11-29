module packbench/pack3dcli

go 1.22

require (
	github.com/fogleman/fauxgl v0.0.0-20250110135958-abf826acbbbd
	github.com/fogleman/pack3d v0.0.0
)

require github.com/fogleman/simplify v0.0.0-20170216171241-d32f302d5046 // indirect

replace github.com/fogleman/pack3d => ../third_party/pack3d

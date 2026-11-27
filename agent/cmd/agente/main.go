// Command agente es el ejecutable que corre un técnico en cada equipo.
// Por ahora solo informa su versión; la recolección llega con el cambio de enrolamiento.
package main

import "fmt"

// version se fija al compilar con -ldflags "-X main.version=<versión>".
var version = "dev"

func main() {
	fmt.Printf("agente inventario-ti %s\n", version)
}

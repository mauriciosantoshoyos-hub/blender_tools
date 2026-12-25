package core

import "testing"

func TestPlanMigrations(t *testing.T) {
	plan, err := planMigrations([]string{"0010_b.sql", "0002_a.sql"})
	if err != nil || len(plan) != 2 || plan[0].version != 2 || plan[1].version != 10 {
		t.Fatalf("got %v, %v", plan, err)
	}
	for _, bad := range [][]string{{"001_x.sql"}, {"0000_x.sql"}, {"0001_a.sql", "0001_b.sql"}, {"embed.go"}} {
		if _, err := planMigrations(bad); err == nil {
			t.Errorf("%v was accepted", bad)
		}
	}
}

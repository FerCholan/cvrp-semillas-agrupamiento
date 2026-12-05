package pilot.acs;

import ro.uaic.info.VrpInstance;
import ro.uaic.info.acs.AcsParameters;
import ro.uaic.info.local.CandidateLists;
import ro.uaic.info.local.Move;
import ro.uaic.info.local.MoveEvaluator;
import ro.uaic.info.local.Neighbourhood;
import ro.uaic.info.local.RouteState;
import ro.uaic.info.local.TwoOpt;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Random;

/**
 * Check harness (GPL-3.0, part of the local ACS adaptation). On random asymmetric
 * instances and random routes it compares every evaluated 2-opt / Or-opt delta with
 * the full recomputation of the solution cost, verifies that the best-improvement
 * scan never misses an improving relocation or reversal, and that TwoOpt.improve
 * reports the true gain. Odd-numbered instances are made symmetric so the symmetric
 * fast path (reversalDelta skipped) is checked against the same brute force.
 * The prefilters of tryRelocate and tryTwoOpt are exercised through best() with
 * evaluators that accept only one move family, compared with the minimum over all
 * factory moves of that family. A short AdaptedAcs run checks that pheromone is
 * directed ({@code symmetric == false}, tau[i][j] != tau[j][i]) on asymmetric
 * matrices and mirrored on symmetric ones.
 * Exit code 0 and "OK" on success; mismatches are printed.
 *
 * Usage: java pilot.acs.AsymmetricDeltaCheck [instances] [seed]
 */
public final class AsymmetricDeltaCheck {
    private static final double TOL = 1e-6;
    private static long checks = 0;
    private static long failures = 0;
    private static long directedPheromoneChecks = 0;
    private static long mirroredPheromoneChecks = 0;
    private static long familyChecks = 0;

    private static final MoveEvaluator RELOCATE_ONLY =
        m -> m instanceof Move.Relocate && m.delta() < -Neighbourhood.EPSILON ? m.delta() : Double.NaN;
    private static final MoveEvaluator TWO_OPT_ONLY =
        m -> m instanceof Move.TwoOpt && m.delta() < -Neighbourhood.EPSILON ? m.delta() : Double.NaN;

    /** best(evaluator) must find the minimum improving delta of its family (prefilters never hide it). */
    private static void checkFamily(Neighbourhood nb, VrpInstance in, List<List<Integer>> base,
                                    MoveEvaluator evaluator, double minTrue, String label) {
        Move best = nb.best(new RouteState(in, copy(base)), evaluator);
        checks++;
        familyChecks++;
        if (minTrue < -Neighbourhood.EPSILON) {
            if (best == null) fail(label + " prefilter hid every improving move; minTrue=" + minTrue + " routes=" + base);
            else {
                checkMove(in, base, best, label);
                if (Math.abs(best.delta() - minTrue) > TOL)
                    fail(label + " best=" + best.delta() + " brute force=" + minTrue + " routes=" + base);
            }
        } else if (best != null) {
            fail(label + " returned a move although none improves: " + best + " routes=" + base);
        }
    }

    private static void checkPheromone(VrpInstance in, boolean expectSymmetric, List<List<Integer>> start, String label) {
        AdaptedAcs acs = new AdaptedAcs(in, AcsParameters.DEFAULT.withIterations(1), new Random(7),
            new CandidateLists(in, 30), System.nanoTime() + 5_000_000_000L, in.getDimension(), s -> { }, () -> { });
        checks++;
        if (acs.isSymmetric() != expectSymmetric)
            fail(label + " isSymmetric=" + acs.isSymmetric() + " expected=" + expectSymmetric);
        acs.solveLimited(start); // global update on the seed, then one colony iteration
        boolean mirrored = true;
        int n = in.getDimension();
        for (int i = 0; i < n; i++) for (int j = i + 1; j < n; j++)
            if (acs.getPheromone(i, j) != acs.getPheromone(j, i)) mirrored = false;
        checks++;
        if (expectSymmetric) mirroredPheromoneChecks++; else directedPheromoneChecks++;
        if (expectSymmetric && !mirrored) fail(label + " pheromone not mirrored on a symmetric matrix");
        if (!expectSymmetric && mirrored) fail(label + " pheromone mirrored on an asymmetric matrix");
    }

    private static void fail(String what) {
        failures++;
        if (failures <= 20) System.out.println("MISMATCH " + what);
    }

    private static List<List<Integer>> copy(List<List<Integer>> routes) {
        List<List<Integer>> result = new ArrayList<>();
        for (List<Integer> r : routes) result.add(new ArrayList<>(r));
        return result;
    }

    private static double actualCost(VrpInstance in, RouteState s) {
        double total = 0;
        for (int r = 0; r < s.numberOfRoutes(); r++) {
            List<Integer> route = s.route(r);
            for (int p = 1; p < route.size(); p++) total += in.getDistance(route.get(p - 1), route.get(p));
        }
        return total;
    }

    private static double applied(VrpInstance in, List<List<Integer>> customerRoutes, Move move) {
        RouteState s = new RouteState(in, copy(customerRoutes));
        double before = actualCost(in, s);
        s.apply(move);
        return actualCost(in, s) - before;
    }

    private static void checkMove(VrpInstance in, List<List<Integer>> routes, Move move, String label) {
        if (move == null) return;
        checks++;
        double expected = applied(in, routes, move);
        if (Math.abs(expected - move.delta()) > TOL)
            fail(label + " delta=" + move.delta() + " actual=" + expected + " routes=" + routes + " move=" + move);
    }

    public static void main(String[] args) {
        int instances = args.length > 0 ? Integer.parseInt(args[0]) : 40;
        long seed = args.length > 1 ? Long.parseLong(args[1]) : 12345L;
        Random random = new Random(seed);
        for (int t = 0; t < instances; t++) {
            int n = 8 + random.nextInt(10);
            double[][] d = new double[n][n];
            for (int i = 0; i < n; i++) for (int j = 0; j < n; j++)
                if (i != j) d[i][j] = 1 + random.nextInt(100);
            boolean symmetricInstance = t % 2 == 1;
            if (symmetricInstance)
                for (int i = 0; i < n; i++) for (int j = i + 1; j < n; j++) d[j][i] = d[i][j];
            int[] demand = new int[n];
            for (int i = 1; i < n; i++) demand[i] = 1 + random.nextInt(3);
            VrpInstance in = new VrpInstance("asym", 1000, demand, d);
            Neighbourhood nb = new Neighbourhood(in, new CandidateLists(in, n));

            for (int rep = 0; rep < 5; rep++) {
                List<Integer> perm = new ArrayList<>();
                for (int i = 1; i < n; i++) perm.add(i);
                Collections.shuffle(perm, random);
                int k = 1 + random.nextInt(3);
                List<List<Integer>> routes = new ArrayList<>();
                for (int r = 0; r < k; r++) routes.add(new ArrayList<>());
                for (int c : perm) routes.get(random.nextInt(k)).add(c);
                routes.removeIf(List::isEmpty);
                RouteState s = new RouteState(in, copy(routes));
                List<List<Integer>> base = s.toCustomerRoutes();
                double minTrue = 0;
                double minReloc = 0;
                double minTwo = 0;

                for (int r = 0; r < s.numberOfRoutes(); r++) {
                    int size = s.route(r).size();
                    for (int i = 1; i < size - 1; i++) for (int j = i + 1; j < size - 1; j++) {
                        Move m = nb.twoOpt(s, r, i, j);
                        checkMove(in, base, m, "twoOpt");
                        if (m != null) {
                            double a = applied(in, base, m);
                            minTrue = Math.min(minTrue, a);
                            minTwo = Math.min(minTwo, a);
                        }
                    }
                    for (int start = 1; start <= size - 2; start++)
                        for (int len = 1; len <= Neighbourhood.MAX_SEGMENT && start + len - 1 <= size - 2; len++)
                            for (int to = 0; to < s.numberOfRoutes(); to++)
                                for (int after = 0; after <= s.route(to).size() - 2; after++)
                                    for (boolean rev : new boolean[] {false, true}) {
                                        Move m = nb.relocate(s, r, start, len, rev, to, after);
                                        checkMove(in, base, m, "relocate(rev=" + rev + ")");
                                        if (m != null) {
                                            double a = applied(in, base, m);
                                            minTrue = Math.min(minTrue, a);
                                            minReloc = Math.min(minReloc, a);
                                        }
                                    }
                }
                Move best = nb.best(new RouteState(in, copy(base)), MoveEvaluator.IMPROVING);
                checks++;
                if (best != null) checkMove(in, base, best, "best");
                if (minTrue < -1e-7 && (best == null || best.delta() > minTrue + TOL))
                    fail("best() missed improving move: bestDelta=" + (best == null ? "null" : best.delta())
                        + " minTrue=" + minTrue + " routes=" + base);

                checkFamily(nb, in, base, RELOCATE_ONLY, minReloc, "relocate prefilter");
                checkFamily(nb, in, base, TWO_OPT_ONLY, minTwo, "twoOpt prefilter");
                if (rep == 0) checkPheromone(in, symmetricInstance, base, symmetricInstance ? "symmetric" : "asymmetric");

                // Intra-route 2-opt: reported gain equals the real cost decrease and the result is 2-optimal.
                List<List<Integer>> work = copy(base);
                for (List<Integer> route : work) {
                    double before = routeCost(in, route);
                    double gain = TwoOpt.improve(in, route);
                    double after = routeCost(in, route);
                    checks++;
                    if (Math.abs((before - after) - gain) > TOL)
                        fail("TwoOpt.improve gain=" + gain + " actual=" + (before - after) + " route=" + route);
                    for (int i = 0; i < route.size(); i++) for (int j = i + 1; j < route.size(); j++) {
                        List<Integer> cand = new ArrayList<>(route);
                        Collections.reverse(cand.subList(i, j + 1));
                        checks++;
                        if (routeCost(in, cand) < after - 1e-7)
                            fail("TwoOpt.improve left an improving reversal i=" + i + " j=" + j + " route=" + route);
                    }
                }
            }
        }
        if (failures > 0) {
            System.out.println("FAILED mismatches=" + failures + " checks=" + checks);
            System.exit(1);
        }
        System.out.println("OK checks=" + checks + " family_checks=" + familyChecks
            + " directed_pheromone=" + directedPheromoneChecks + " mirrored_pheromone=" + mirroredPheromoneChecks);
    }

    private static double routeCost(VrpInstance in, List<Integer> route) {
        double total = in.getDistance(0, route.get(0));
        for (int k = 1; k < route.size(); k++) total += in.getDistance(route.get(k - 1), route.get(k));
        return total + in.getDistance(route.get(route.size() - 1), 0);
    }
}

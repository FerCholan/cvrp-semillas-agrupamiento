package pilot.acs;

import ro.uaic.info.Solution;
import ro.uaic.info.VrpInstance;
import ro.uaic.info.acs.AcsParameters;
import ro.uaic.info.local.CandidateLists;
import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.lang.management.ManagementFactory;
import java.lang.management.ThreadMXBean;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.Random;
import java.util.StringTokenizer;

/** Persistent worker. Input is an ASCII numeric protocol; output is JSON lines. */
public final class AcsWorker {
    /** CPU time of the solving thread. Loaded with the class, before "ready": outside every budget. */
    private static final ThreadMXBean THREADS = ManagementFactory.getThreadMXBean();
    private static final boolean THREAD_CPU =
        THREADS.isCurrentThreadCpuTimeSupported() && THREADS.isThreadCpuTimeEnabled();

    private static void emit(String message) {
        System.out.println(message);
        System.out.flush();
    }
    private static String routes(Solution solution) {
        return solution == null ? "null" : solution.getRoutes().toString();
    }
    private static long threadCpu() {
        return THREAD_CPU ? THREADS.getCurrentThreadCpuTime() : -1;
    }
    /** CPU seconds of this thread since {@code start} (nanoseconds), or null when the JVM cannot measure it. */
    private static String threadCpuSince(long start) {
        long now = threadCpu();
        return start < 0 || now < 0 ? "null" : Double.toString((now - start) / 1e9);
    }
    private static void solve(String line) {
        long received = System.nanoTime();
        long cpuStart = threadCpu();
        StringTokenizer t = new StringTokenizer(line);
        long nanos = Long.parseLong(t.nextToken());
        long deadline = nanos < 0 ? Long.MAX_VALUE : received + nanos;
        int n = Integer.parseInt(t.nextToken());
        int capacity = Integer.parseInt(t.nextToken());
        int fleet = Integer.parseInt(t.nextToken());
        long seed = Long.parseLong(t.nextToken());
        int iterations = Integer.parseInt(t.nextToken());
        int routeCount = Integer.parseInt(t.nextToken());
        int[] demand = new int[n];
        for (int i = 0; i < n; i++) demand[i] = Integer.parseInt(t.nextToken());
        double[][] distances = new double[n][n];
        for (int i = 0; i < n; i++) for (int j = 0; j < n; j++)
            distances[i][j] = Long.parseLong(t.nextToken());
        List<List<Integer>> initial = routeCount < 0 ? null : new ArrayList<>();
        for (int r = 0; r < routeCount; r++) {
            int length = Integer.parseInt(t.nextToken());
            List<Integer> route = new ArrayList<>();
            for (int j = 0; j < length; j++) route.add(Integer.parseInt(t.nextToken()));
            initial.add(route);
        }
        if (t.hasMoreTokens()) throw new IllegalArgumentException("trailing request fields");
        if (fleet < 1 || iterations < 1) throw new IllegalArgumentException("invalid fleet or iterations");
        VrpInstance instance = new VrpInstance("pilot", capacity, demand, distances);
        if (initial != null && Solution.of(instance, initial).getNumberOfRoutes() > fleet)
            throw new IllegalArgumentException("initial solution exceeds fleet");
        // The observer and the progress notice read the solver's counters (completed colonies and ants). Neither runs
        // inside the constructor, so ref[0] is set before the first call.
        AdaptedAcs[] ref = new AdaptedAcs[1];
        AdaptedAcs solver = new AdaptedAcs(instance,
            AcsParameters.DEFAULT.withIterations(iterations), new Random(seed),
            new CandidateLists(instance, 30), deadline, fleet,
            solution -> emit("{\"event\":\"improvement\",\"cost\":" + (long)solution.getCost()
                + ",\"iterations\":" + ref[0].iterationsCompleted + ",\"ants\":" + ref[0].antsCompleted
                + ",\"routes\":" + routes(solution) + "}"),
            () -> emit("{\"event\":\"progress\",\"iterations\":" + ref[0].iterationsCompleted
                + ",\"ants\":" + ref[0].antsCompleted + "}"));
        ref[0] = solver;
        emit("{\"event\":\"initialized\"}");
        Solution best = solver.solveLimited(initial);
        emit("{\"event\":\"done\",\"routes\":" + routes(best)
            + ",\"cost\":" + (best == null ? "null" : Long.toString((long)best.getCost()))
            + ",\"iterations\":" + solver.iterationsCompleted
            + ",\"ants\":" + solver.antsCompleted
            + ",\"rejected_fleet_observations\":" + solver.rejectedFleetObservations
            + ",\"feasible_observations\":" + solver.feasibleObservations
            + ",\"elapsed_worker_s\":" + ((System.nanoTime() - received) / 1e9)
            + ",\"cpu_thread_s\":" + threadCpuSince(cpuStart) + "}");
    }
    public static void main(String[] args) throws Exception {
        BufferedReader reader = new BufferedReader(new InputStreamReader(System.in, StandardCharsets.UTF_8));
        emit("{\"event\":\"ready\"}");
        String line;
        while ((line = reader.readLine()) != null && !line.equals("QUIT")) {
            try { solve(line); }
            catch (Exception error) {
                // Stack trace goes to stderr; avoid corrupting the numeric event protocol.
                error.printStackTrace(System.err);
                emit("{\"event\":\"error\",\"type\":\"" + error.getClass().getSimpleName() + "\"}");
            }
        }
    }
}

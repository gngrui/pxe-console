#!/usr/bin/env bash
# PXE Fleet single-file launcher
work=$(mktemp -d) || exit 1
trap 'rm -rf -- "$work"' EXIT
mkdir "$work/src" || exit 1
cat > "$work/src/stream.c" <<'STREAM_SOURCE'
/*-----------------------------------------------------------------------*/
/* Program: STREAM                                                       */
/* Revision: $Id: stream.c,v 5.10 2013/01/17 16:01:06 mccalpin Exp mccalpin $ */
/* Original code developed by John D. McCalpin                           */
/* Programmers: John D. McCalpin                                         */
/*              Joe R. Zagar                                             */
/*                                                                       */
/* This program measures memory transfer rates in MB/s for simple        */
/* computational kernels coded in C.                                     */
/*-----------------------------------------------------------------------*/
/* Copyright 1991-2013: John D. McCalpin                                 */
/*-----------------------------------------------------------------------*/
/* License:                                                              */
/*  1. You are free to use this program and/or to redistribute           */
/*     this program.                                                     */
/*  2. You are free to modify this program for your own use,             */
/*     including commercial use, subject to the publication              */
/*     restrictions in item 3.                                           */
/*  3. You are free to publish results obtained from running this        */
/*     program, or from works that you derive from this program,         */
/*     with the following limitations:                                   */
/*     3a. In order to be referred to as "STREAM benchmark results",     */
/*         published results must be in conformance to the STREAM        */
/*         Run Rules, (briefly reviewed below) published at              */
/*         http://www.cs.virginia.edu/stream/ref.html                    */
/*         and incorporated herein by reference.                         */
/*         As the copyright holder, John McCalpin retains the            */
/*         right to determine conformity with the Run Rules.             */
/*     3b. Results based on modified source code or on runs not in       */
/*         accordance with the STREAM Run Rules must be clearly          */
/*         labelled whenever they are published.  Examples of            */
/*         proper labelling include:                                     */
/*           "tuned STREAM benchmark results"                            */
/*           "based on a variant of the STREAM benchmark code"           */
/*         Other comparable, clear, and reasonable labelling is          */
/*         acceptable.                                                   */
/*     3c. Submission of results to the STREAM benchmark web site        */
/*         is encouraged, but not required.                              */
/*  4. Use of this program or creation of derived works based on this    */
/*     program constitutes acceptance of these licensing restrictions.   */
/*  5. Absolutely no warranty is expressed or implied.                   */
/*-----------------------------------------------------------------------*/
# include <stdio.h>
# include <unistd.h>
# include <math.h>
# include <float.h>
# include <limits.h>
# include <sys/time.h>

/*-----------------------------------------------------------------------
 * INSTRUCTIONS:
 *
 *	1) STREAM requires different amounts of memory to run on different
 *           systems, depending on both the system cache size(s) and the
 *           granularity of the system timer.
 *     You should adjust the value of 'STREAM_ARRAY_SIZE' (below)
 *           to meet *both* of the following criteria:
 *       (a) Each array must be at least 4 times the size of the
 *           available cache memory. I don't worry about the difference
 *           between 10^6 and 2^20, so in practice the minimum array size
 *           is about 3.8 times the cache size.
 *           Example 1: One Xeon E3 with 8 MB L3 cache
 *               STREAM_ARRAY_SIZE should be >= 4 million, giving
 *               an array size of 30.5 MB and a total memory requirement
 *               of 91.5 MB.  
 *           Example 2: Two Xeon E5's with 20 MB L3 cache each (using OpenMP)
 *               STREAM_ARRAY_SIZE should be >= 20 million, giving
 *               an array size of 153 MB and a total memory requirement
 *               of 458 MB.  
 *       (b) The size should be large enough so that the 'timing calibration'
 *           output by the program is at least 20 clock-ticks.  
 *           Example: most versions of Windows have a 10 millisecond timer
 *               granularity.  20 "ticks" at 10 ms/tic is 200 milliseconds.
 *               If the chip is capable of 10 GB/s, it moves 2 GB in 200 msec.
 *               This means the each array must be at least 1 GB, or 128M elements.
 *
 *      Version 5.10 increases the default array size from 2 million
 *          elements to 10 million elements in response to the increasing
 *          size of L3 caches.  The new default size is large enough for caches
 *          up to 20 MB. 
 *      Version 5.10 changes the loop index variables from "register int"
 *          to "ssize_t", which allows array indices >2^32 (4 billion)
 *          on properly configured 64-bit systems.  Additional compiler options
 *          (such as "-mcmodel=medium") may be required for large memory runs.
 *
 *      Array size can be set at compile time without modifying the source
 *          code for the (many) compilers that support preprocessor definitions
 *          on the compile line.  E.g.,
 *                gcc -O -DSTREAM_ARRAY_SIZE=100000000 stream.c -o stream.100M
 *          will override the default size of 10M with a new size of 100M elements
 *          per array.
 */
#ifndef STREAM_ARRAY_SIZE
#   define STREAM_ARRAY_SIZE	10000000
#endif

/*  2) STREAM runs each kernel "NTIMES" times and reports the *best* result
 *         for any iteration after the first, therefore the minimum value
 *         for NTIMES is 2.
 *      There are no rules on maximum allowable values for NTIMES, but
 *         values larger than the default are unlikely to noticeably
 *         increase the reported performance.
 *      NTIMES can also be set on the compile line without changing the source
 *         code using, for example, "-DNTIMES=7".
 */
#ifdef NTIMES
#if NTIMES<=1
#   define NTIMES	10
#endif
#endif
#ifndef NTIMES
#   define NTIMES	10
#endif

/*  Users are allowed to modify the "OFFSET" variable, which *may* change the
 *         relative alignment of the arrays (though compilers may change the 
 *         effective offset by making the arrays non-contiguous on some systems). 
 *      Use of non-zero values for OFFSET can be especially helpful if the
 *         STREAM_ARRAY_SIZE is set to a value close to a large power of 2.
 *      OFFSET can also be set on the compile line without changing the source
 *         code using, for example, "-DOFFSET=56".
 */
#ifndef OFFSET
#   define OFFSET	0
#endif

/*
 *	3) Compile the code with optimization.  Many compilers generate
 *       unreasonably bad code before the optimizer tightens things up.  
 *     If the results are unreasonably good, on the other hand, the
 *       optimizer might be too smart for me!
 *
 *     For a simple single-core version, try compiling with:
 *            cc -O stream.c -o stream
 *     This is known to work on many, many systems....
 *
 *     To use multiple cores, you need to tell the compiler to obey the OpenMP
 *       directives in the code.  This varies by compiler, but a common example is
 *            gcc -O -fopenmp stream.c -o stream_omp
 *       The environment variable OMP_NUM_THREADS allows runtime control of the 
 *         number of threads/cores used when the resulting "stream_omp" program
 *         is executed.
 *
 *     To run with single-precision variables and arithmetic, simply add
 *         -DSTREAM_TYPE=float
 *     to the compile line.
 *     Note that this changes the minimum array sizes required --- see (1) above.
 *
 *     The preprocessor directive "TUNED" does not do much -- it simply causes the 
 *       code to call separate functions to execute each kernel.  Trivial versions
 *       of these functions are provided, but they are *not* tuned -- they just 
 *       provide predefined interfaces to be replaced with tuned code.
 *
 *
 *	4) Optional: Mail the results to mccalpin@cs.virginia.edu
 *	   Be sure to include info that will help me understand:
 *		a) the computer hardware configuration (e.g., processor model, memory type)
 *		b) the compiler name/version and compilation flags
 *      c) any run-time information (such as OMP_NUM_THREADS)
 *		d) all of the output from the test case.
 *
 * Thanks!
 *
 *-----------------------------------------------------------------------*/

# define HLINE "-------------------------------------------------------------\n"

# ifndef MIN
# define MIN(x,y) ((x)<(y)?(x):(y))
# endif
# ifndef MAX
# define MAX(x,y) ((x)>(y)?(x):(y))
# endif

#ifndef STREAM_TYPE
#define STREAM_TYPE double
#endif

static STREAM_TYPE	a[STREAM_ARRAY_SIZE+OFFSET],
			b[STREAM_ARRAY_SIZE+OFFSET],
			c[STREAM_ARRAY_SIZE+OFFSET];

static double	avgtime[4] = {0}, maxtime[4] = {0},
		mintime[4] = {FLT_MAX,FLT_MAX,FLT_MAX,FLT_MAX};

static char	*label[4] = {"Copy:      ", "Scale:     ",
    "Add:       ", "Triad:     "};

static double	bytes[4] = {
    2 * sizeof(STREAM_TYPE) * STREAM_ARRAY_SIZE,
    2 * sizeof(STREAM_TYPE) * STREAM_ARRAY_SIZE,
    3 * sizeof(STREAM_TYPE) * STREAM_ARRAY_SIZE,
    3 * sizeof(STREAM_TYPE) * STREAM_ARRAY_SIZE
    };

extern double mysecond();
extern void checkSTREAMresults();
#ifdef TUNED
extern void tuned_STREAM_Copy();
extern void tuned_STREAM_Scale(STREAM_TYPE scalar);
extern void tuned_STREAM_Add();
extern void tuned_STREAM_Triad(STREAM_TYPE scalar);
#endif
#ifdef _OPENMP
extern int omp_get_num_threads();
#endif
int
main()
    {
    int			quantum, checktick();
    int			BytesPerWord;
    int			k;
    ssize_t		j;
    STREAM_TYPE		scalar;
    double		t, times[4][NTIMES];

    /* --- SETUP --- determine precision and check timing --- */

    printf(HLINE);
    printf("STREAM version $Revision: 5.10 $\n");
    printf(HLINE);
    BytesPerWord = sizeof(STREAM_TYPE);
    printf("This system uses %d bytes per array element.\n",
	BytesPerWord);

    printf(HLINE);
#ifdef N
    printf("*****  WARNING: ******\n");
    printf("      It appears that you set the preprocessor variable N when compiling this code.\n");
    printf("      This version of the code uses the preprocessor variable STREAM_ARRAY_SIZE to control the array size\n");
    printf("      Reverting to default value of STREAM_ARRAY_SIZE=%llu\n",(unsigned long long) STREAM_ARRAY_SIZE);
    printf("*****  WARNING: ******\n");
#endif

    printf("Array size = %llu (elements), Offset = %d (elements)\n" , (unsigned long long) STREAM_ARRAY_SIZE, OFFSET);
    printf("Memory per array = %.1f MiB (= %.1f GiB).\n", 
	BytesPerWord * ( (double) STREAM_ARRAY_SIZE / 1024.0/1024.0),
	BytesPerWord * ( (double) STREAM_ARRAY_SIZE / 1024.0/1024.0/1024.0));
    printf("Total memory required = %.1f MiB (= %.1f GiB).\n",
	(3.0 * BytesPerWord) * ( (double) STREAM_ARRAY_SIZE / 1024.0/1024.),
	(3.0 * BytesPerWord) * ( (double) STREAM_ARRAY_SIZE / 1024.0/1024./1024.));
    printf("Each kernel will be executed %d times.\n", NTIMES);
    printf(" The *best* time for each kernel (excluding the first iteration)\n"); 
    printf(" will be used to compute the reported bandwidth.\n");

#ifdef _OPENMP
    printf(HLINE);
#pragma omp parallel 
    {
#pragma omp master
	{
	    k = omp_get_num_threads();
	    printf ("Number of Threads requested = %i\n",k);
        }
    }
#endif

#ifdef _OPENMP
	k = 0;
#pragma omp parallel
#pragma omp atomic 
		k++;
    printf ("Number of Threads counted = %i\n",k);
#endif

    /* Get initial value for system clock. */
#pragma omp parallel for
    for (j=0; j<STREAM_ARRAY_SIZE; j++) {
	    a[j] = 1.0;
	    b[j] = 2.0;
	    c[j] = 0.0;
	}

    printf(HLINE);

    if  ( (quantum = checktick()) >= 1) 
	printf("Your clock granularity/precision appears to be "
	    "%d microseconds.\n", quantum);
    else {
	printf("Your clock granularity appears to be "
	    "less than one microsecond.\n");
	quantum = 1;
    }

    t = mysecond();
#pragma omp parallel for
    for (j = 0; j < STREAM_ARRAY_SIZE; j++)
		a[j] = 2.0E0 * a[j];
    t = 1.0E6 * (mysecond() - t);

    printf("Each test below will take on the order"
	" of %d microseconds.\n", (int) t  );
    printf("   (= %d clock ticks)\n", (int) (t/quantum) );
    printf("Increase the size of the arrays if this shows that\n");
    printf("you are not getting at least 20 clock ticks per test.\n");

    printf(HLINE);

    printf("WARNING -- The above is only a rough guideline.\n");
    printf("For best results, please be sure you know the\n");
    printf("precision of your system timer.\n");
    printf(HLINE);
    
    /*	--- MAIN LOOP --- repeat test cases NTIMES times --- */

    scalar = 3.0;
    for (k=0; k<NTIMES; k++)
	{
	times[0][k] = mysecond();
#ifdef TUNED
        tuned_STREAM_Copy();
#else
#pragma omp parallel for
	for (j=0; j<STREAM_ARRAY_SIZE; j++)
	    c[j] = a[j];
#endif
	times[0][k] = mysecond() - times[0][k];
	
	times[1][k] = mysecond();
#ifdef TUNED
        tuned_STREAM_Scale(scalar);
#else
#pragma omp parallel for
	for (j=0; j<STREAM_ARRAY_SIZE; j++)
	    b[j] = scalar*c[j];
#endif
	times[1][k] = mysecond() - times[1][k];
	
	times[2][k] = mysecond();
#ifdef TUNED
        tuned_STREAM_Add();
#else
#pragma omp parallel for
	for (j=0; j<STREAM_ARRAY_SIZE; j++)
	    c[j] = a[j]+b[j];
#endif
	times[2][k] = mysecond() - times[2][k];
	
	times[3][k] = mysecond();
#ifdef TUNED
        tuned_STREAM_Triad(scalar);
#else
#pragma omp parallel for
	for (j=0; j<STREAM_ARRAY_SIZE; j++)
	    a[j] = b[j]+scalar*c[j];
#endif
	times[3][k] = mysecond() - times[3][k];
	}

    /*	--- SUMMARY --- */

    for (k=1; k<NTIMES; k++) /* note -- skip first iteration */
	{
	for (j=0; j<4; j++)
	    {
	    avgtime[j] = avgtime[j] + times[j][k];
	    mintime[j] = MIN(mintime[j], times[j][k]);
	    maxtime[j] = MAX(maxtime[j], times[j][k]);
	    }
	}
    
    printf("Function    Best Rate MB/s  Avg time     Min time     Max time\n");
    for (j=0; j<4; j++) {
		avgtime[j] = avgtime[j]/(double)(NTIMES-1);

		printf("%s%12.1f  %11.6f  %11.6f  %11.6f\n", label[j],
	       1.0E-06 * bytes[j]/mintime[j],
	       avgtime[j],
	       mintime[j],
	       maxtime[j]);
    }
    printf(HLINE);

    /* --- Check Results --- */
    checkSTREAMresults();
    printf(HLINE);

    return 0;
}

# define	M	20

int
checktick()
    {
    int		i, minDelta, Delta;
    double	t1, t2, timesfound[M];

/*  Collect a sequence of M unique time values from the system. */

    for (i = 0; i < M; i++) {
	t1 = mysecond();
	while( ((t2=mysecond()) - t1) < 1.0E-6 )
	    ;
	timesfound[i] = t1 = t2;
	}

/*
 * Determine the minimum difference between these M values.
 * This result will be our estimate (in microseconds) for the
 * clock granularity.
 */

    minDelta = 1000000;
    for (i = 1; i < M; i++) {
	Delta = (int)( 1.0E6 * (timesfound[i]-timesfound[i-1]));
	minDelta = MIN(minDelta, MAX(Delta,0));
	}

   return(minDelta);
    }



/* A gettimeofday routine to give access to the wall
   clock timer on most UNIX-like systems.  */

#include <sys/time.h>

double mysecond()
{
        struct timeval tp;
        struct timezone tzp;
        int i;

        i = gettimeofday(&tp,&tzp);
        return ( (double) tp.tv_sec + (double) tp.tv_usec * 1.e-6 );
}

#ifndef abs
#define abs(a) ((a) >= 0 ? (a) : -(a))
#endif
void checkSTREAMresults ()
{
	STREAM_TYPE aj,bj,cj,scalar;
	STREAM_TYPE aSumErr,bSumErr,cSumErr;
	STREAM_TYPE aAvgErr,bAvgErr,cAvgErr;
	double epsilon;
	ssize_t	j;
	int	k,ierr,err;

    /* reproduce initialization */
	aj = 1.0;
	bj = 2.0;
	cj = 0.0;
    /* a[] is modified during timing check */
	aj = 2.0E0 * aj;
    /* now execute timing loop */
	scalar = 3.0;
	for (k=0; k<NTIMES; k++)
        {
            cj = aj;
            bj = scalar*cj;
            cj = aj+bj;
            aj = bj+scalar*cj;
        }

    /* accumulate deltas between observed and expected results */
	aSumErr = 0.0;
	bSumErr = 0.0;
	cSumErr = 0.0;
	for (j=0; j<STREAM_ARRAY_SIZE; j++) {
		aSumErr += abs(a[j] - aj);
		bSumErr += abs(b[j] - bj);
		cSumErr += abs(c[j] - cj);
		// if (j == 417) printf("Index 417: c[j]: %f, cj: %f\n",c[j],cj);	// MCCALPIN
	}
	aAvgErr = aSumErr / (STREAM_TYPE) STREAM_ARRAY_SIZE;
	bAvgErr = bSumErr / (STREAM_TYPE) STREAM_ARRAY_SIZE;
	cAvgErr = cSumErr / (STREAM_TYPE) STREAM_ARRAY_SIZE;

	if (sizeof(STREAM_TYPE) == 4) {
		epsilon = 1.e-6;
	}
	else if (sizeof(STREAM_TYPE) == 8) {
		epsilon = 1.e-13;
	}
	else {
		printf("WEIRD: sizeof(STREAM_TYPE) = %lu\n",sizeof(STREAM_TYPE));
		epsilon = 1.e-6;
	}

	err = 0;
	if (abs(aAvgErr/aj) > epsilon) {
		err++;
		printf ("Failed Validation on array a[], AvgRelAbsErr > epsilon (%e)\n",epsilon);
		printf ("     Expected Value: %e, AvgAbsErr: %e, AvgRelAbsErr: %e\n",aj,aAvgErr,abs(aAvgErr)/aj);
		ierr = 0;
		for (j=0; j<STREAM_ARRAY_SIZE; j++) {
			if (abs(a[j]/aj-1.0) > epsilon) {
				ierr++;
#ifdef VERBOSE
				if (ierr < 10) {
					printf("         array a: index: %ld, expected: %e, observed: %e, relative error: %e\n",
						j,aj,a[j],abs((aj-a[j])/aAvgErr));
				}
#endif
			}
		}
		printf("     For array a[], %d errors were found.\n",ierr);
	}
	if (abs(bAvgErr/bj) > epsilon) {
		err++;
		printf ("Failed Validation on array b[], AvgRelAbsErr > epsilon (%e)\n",epsilon);
		printf ("     Expected Value: %e, AvgAbsErr: %e, AvgRelAbsErr: %e\n",bj,bAvgErr,abs(bAvgErr)/bj);
		printf ("     AvgRelAbsErr > Epsilon (%e)\n",epsilon);
		ierr = 0;
		for (j=0; j<STREAM_ARRAY_SIZE; j++) {
			if (abs(b[j]/bj-1.0) > epsilon) {
				ierr++;
#ifdef VERBOSE
				if (ierr < 10) {
					printf("         array b: index: %ld, expected: %e, observed: %e, relative error: %e\n",
						j,bj,b[j],abs((bj-b[j])/bAvgErr));
				}
#endif
			}
		}
		printf("     For array b[], %d errors were found.\n",ierr);
	}
	if (abs(cAvgErr/cj) > epsilon) {
		err++;
		printf ("Failed Validation on array c[], AvgRelAbsErr > epsilon (%e)\n",epsilon);
		printf ("     Expected Value: %e, AvgAbsErr: %e, AvgRelAbsErr: %e\n",cj,cAvgErr,abs(cAvgErr)/cj);
		printf ("     AvgRelAbsErr > Epsilon (%e)\n",epsilon);
		ierr = 0;
		for (j=0; j<STREAM_ARRAY_SIZE; j++) {
			if (abs(c[j]/cj-1.0) > epsilon) {
				ierr++;
#ifdef VERBOSE
				if (ierr < 10) {
					printf("         array c: index: %ld, expected: %e, observed: %e, relative error: %e\n",
						j,cj,c[j],abs((cj-c[j])/cAvgErr));
				}
#endif
			}
		}
		printf("     For array c[], %d errors were found.\n",ierr);
	}
	if (err == 0) {
		printf ("Solution Validates: avg error less than %e on all three arrays\n",epsilon);
	}
#ifdef VERBOSE
	printf ("Results Validation Verbose Results: \n");
	printf ("    Expected a(1), b(1), c(1): %f %f %f \n",aj,bj,cj);
	printf ("    Observed a(1), b(1), c(1): %f %f %f \n",a[1],b[1],c[1]);
	printf ("    Rel Errors on a, b, c:     %e %e %e \n",abs(aAvgErr/aj),abs(bAvgErr/bj),abs(cAvgErr/cj));
#endif
}

#ifdef TUNED
/* stubs for "tuned" versions of the kernels */
void tuned_STREAM_Copy()
{
	ssize_t j;
#pragma omp parallel for
        for (j=0; j<STREAM_ARRAY_SIZE; j++)
            c[j] = a[j];
}

void tuned_STREAM_Scale(STREAM_TYPE scalar)
{
	ssize_t j;
#pragma omp parallel for
	for (j=0; j<STREAM_ARRAY_SIZE; j++)
	    b[j] = scalar*c[j];
}

void tuned_STREAM_Add()
{
	ssize_t j;
#pragma omp parallel for
	for (j=0; j<STREAM_ARRAY_SIZE; j++)
	    c[j] = a[j]+b[j];
}

void tuned_STREAM_Triad(STREAM_TYPE scalar)
{
	ssize_t j;
#pragma omp parallel for
	for (j=0; j<STREAM_ARRAY_SIZE; j++)
	    a[j] = b[j]+scalar*c[j];
}
/* end of stubs for the "tuned" versions of the kernels */
#endif

STREAM_SOURCE
cat > "$work/bench.sh" <<'STREAM_RUNNER'
#!/usr/bin/env bash
# =============================================================================
# stream_bench.sh — STREAM 内存带宽自动化测试 (Linux, x86_64 / aarch64 含鲲鹏)
#
# 自动完成: 识别拓扑与 L3 → 计算数组大小 → 编译 → 线程扫描 →
#           各 NUMA 节点本地带宽 → 跨节点带宽矩阵 → 整机(first-touch/交错/超线程)
#           → 输出 results.csv 与 summary.md
#
# 用法: ./stream_bench.sh [选项]      详见 --help 与 README.md
# =============================================================================
set -u
set -o pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC_DIR="$SCRIPT_DIR/src"

# ----------------------------- 默认参数 --------------------------------------
NTIMES=20            # 每个内核在一次运行内的迭代次数(STREAM 取最佳)
REPEAT=3             # 每个配置重复运行次数(取各内核最大值)
SIZE_MULT=4          # 数组大小 >= SIZE_MULT × L3 总容量
MIN_ELEMS=80000000   # 数组元素数下限
ELEMS_OVERRIDE=""    # 手动指定元素数
MEM_FRAC=70          # 3 个数组总占用不超过最小节点空闲内存的百分比
OUT=""
CHANNELS=""          # 每个 NUMA 节点的内存通道数(用于理论带宽)
MTS=""               # 内存速率 MT/s
NO_CROSS=0
NO_SMT=0
SET_GOV=0
QUICK=0
THREADS_OVERRIDE=""
SUMMARIZE_ONLY=""
CC_BIN="${CC:-gcc}"

usage() {
cat <<'EOF'
STREAM 内存带宽自动化测试

用法: ./stream_bench.sh [选项]

常用选项:
  -o, --out DIR        结果目录 (默认 ./results/<主机名>_<时间>)
  --channels N         每个 NUMA 节点的内存通道数,用于计算理论带宽与效率
  --mts N              内存速率 MT/s (如 3200);不给则尝试用 dmidecode 读取
  --quick              快速模式: 重复1次, NTIMES=10, 线程点减少, 跳过跨节点和超线程测试
  --no-cross           跳过跨节点(远端访问)矩阵测试
  --no-smt             跳过超线程(全部逻辑核)补充测试
  --set-governor       尝试把 CPU 调频策略设为 performance (需 root + cpupower, 结束后恢复)

高级选项:
  -r, --repeat N       每个配置重复次数 (默认 3)
  -n, --ntimes N       STREAM 内部迭代次数 (默认 20, 至少 2)
  --size-mult N        数组大小 = N × L3 总容量 (默认 4, 官方要求 >= 4)
  --elems N            直接指定数组元素数 (覆盖自动计算)
  --threads "1,2,4"    自定义线程扫描点 (逗号或空格分隔; 总会补上最大值)
  --summarize DIR      只根据已有结果目录重新生成 summary.md
  -h, --help           显示本帮助

环境变量:
  CC=编译器            指定编译器 (默认 gcc)

示例:
  ./stream_bench.sh --channels 8 --mts 3200
  ./stream_bench.sh --quick
  sudo ./stream_bench.sh --set-governor --channels 8 --mts 2933
EOF
}

# ----------------------------- 工具函数 --------------------------------------
need() { command -v "$1" >/dev/null 2>&1; }
log()  { printf '%s\n' "$*"; }
warn() { printf '[警告] %s\n' "$*" >&2; }
die()  { printf '[错误] %s\n' "$*" >&2; exit 1; }

is_uint() { [[ ${1:-} =~ ^[0-9]+$ ]]; }

# ----------------------------- 参数解析 --------------------------------------
while (($#)); do
  case "$1" in
    -h|--help)      usage; exit 0 ;;
    -o|--out)       OUT="${2:?--out 缺少参数}"; shift 2 ;;
    -r|--repeat)    REPEAT="${2:?--repeat 缺少参数}"; shift 2 ;;
    -n|--ntimes)    NTIMES="${2:?--ntimes 缺少参数}"; shift 2 ;;
    --size-mult)    SIZE_MULT="${2:?--size-mult 缺少参数}"; shift 2 ;;
    --elems)        ELEMS_OVERRIDE="${2:?--elems 缺少参数}"; shift 2 ;;
    --channels)     CHANNELS="${2:?--channels 缺少参数}"; shift 2 ;;
    --mts)          MTS="${2:?--mts 缺少参数}"; shift 2 ;;
    --threads)      THREADS_OVERRIDE="${2:?--threads 缺少参数}"; THREADS_OVERRIDE="${THREADS_OVERRIDE//,/ }"; shift 2 ;;
    --no-cross)     NO_CROSS=1; shift ;;
    --no-smt)       NO_SMT=1; shift ;;
    --set-governor) SET_GOV=1; shift ;;
    --quick)        QUICK=1; shift ;;
    --summarize)    SUMMARIZE_ONLY="${2:?--summarize 缺少参数}"; shift 2 ;;
    *) echo "未知选项: $1" >&2; usage; exit 1 ;;
  esac
done

# =============================================================================
# 汇总: 由 results.csv + meta.env 生成 summary.md
# =============================================================================
summarize() {
  local dir=$1
  [[ -r $dir/results.csv && -r $dir/meta.env ]] || { echo "找不到 $dir/results.csv 或 meta.env" >&2; return 1; }
  # shellcheck disable=SC1090,SC1091
  source "$dir/meta.env"
  local csv="$dir/results.csv" md="$dir/summary.md"
  local first=${NODES%% *}
  local cache_x="未知"
  if [[ ${L3_MB:-0} -gt 0 ]]; then
    cache_x=$(awk -v a="$ARRAY_MB" -v l="$L3_MB" 'BEGIN{printf "%.1f", a/l}')
  fi

  {
    echo "# STREAM 内存带宽测试报告"
    echo
    echo "- 主机: $HOST    时间: $DATE"
    echo "- CPU: $CPU_MODEL ($ARCH)"
    echo "- 拓扑: ${SOCKETS} 路 / ${NNODES} 个 NUMA 节点 / ${TOTAL_PHYS} 物理核 / ${TOTAL_LOG} 逻辑核 (每核 ${TPC} 线程)"
    echo "- 每节点物理核: ${NODE_PHYS}  (节点编号: ${NODES})"
    echo "- L3 总容量: ${L3_MB} MiB;数组: ${ELEMS} 元素 (每个 ${ARRAY_MB} MiB × 3),为 L3 总容量的 ${cache_x} 倍"
    echo "- 迭代: NTIMES=${NTIMES}, 每配置重复 ${REPEAT} 次取最大值;编译: ${CFLAGS_USED}"
    if [[ -n ${THEORY_NODE_MBS:-} ]]; then
      echo "- 理论带宽: 每节点 ${CHANNELS} 通道 × ${MTS} MT/s × 8 B = $(awk -v t="$THEORY_NODE_MBS" 'BEGIN{printf "%.1f", t/1000}') GB/s"
    else
      echo "- 理论带宽: 未提供 (--channels / --mts),不计算效率"
    fi
    echo "- 调频策略: ${GOV};透明大页: ${THP}"
    echo
    echo "> 所有带宽单位为 GB/s (1 GB = 10^9 B),取 STREAM 报告的最佳速率。"
    echo

    echo "## 1. 线程扫描 (节点 ${first},本地访问)"
    echo
    awk -F, -v f="$first" '
      NR==1{next}
      ($1=="sweep"||$1=="local") && $2==f && $3==f {
        if(!h){print "| 线程数 | Copy | Scale | Add | Triad | 效率 |"; print "|---:|---:|---:|---:|---:|---:|"; h=1}
        printf "| %s | %.1f | %.1f | %.1f | %.1f | %s |\n",$4,$6,$7,$8,$9,($12==""?"-":$12 "%")
        if($9>mx)mx=$9; n++; t[n]=$4; v[n]=$9
      }
      END{
        if(n){
          for(i=1;i<=n;i++) if(v[i]>=0.95*mx){pl=t[i];break}
          printf "\n峰值 Triad %.1f GB/s;约在 %s 线程达到峰值的 95%% (带宽平台)。\n",mx,pl
        } else print "(未能使用 numactl 绑定节点,线程扫描见第 4 节)"
      }' "$csv"
    echo

    echo "## 2. 各 NUMA 节点本地带宽 (满物理核)"
    echo
    awk -F, '
      NR==1{next}
      $1=="local"{
        if(!h){print "| 节点 | 线程数 | Copy | Scale | Add | Triad | 效率 |"; print "|---:|---:|---:|---:|---:|---:|---:|"; h=1}
        printf "| %s | %s | %.1f | %.1f | %.1f | %.1f | %s |\n",$2,$4,$6,$7,$8,$9,($12==""?"-":$12 "%")
      }
      END{ if(!h) print "(无数据:未能使用 numactl 绑定节点)" }' "$csv"
    echo

    if grep -q '^cross,' "$csv"; then
      echo "## 3. NUMA 访问矩阵 (Triad,行=运行线程所在节点,列=内存所在节点)"
      echo
      awk -F, -v nodes="$NODES" '
        NR==1{next}
        ($1=="local"||$1=="cross"){ m[$2","$3]=$9 }
        END{
          n=split(nodes,N," ")
          printf "| CPU \\ 内存 |"; for(j=1;j<=n;j++) printf " 节点%s |",N[j]; print ""
          printf "|---|"; for(j=1;j<=n;j++) printf "---:|"; print ""
          for(i=1;i<=n;i++){
            printf "| 节点%s |",N[i]
            for(j=1;j<=n;j++){ k=N[i]","N[j]; printf " %s |", ((k in m)? sprintf("%.1f",m[k]) : "-") }
            print ""
          }
        }' "$csv"
      echo
    fi

    if grep -qE '^(all|all-sweep|all-interleave|smt),' "$csv"; then
      echo "## 4. 整机带宽"
      echo
      awk -F, '
        NR==1{next}
        $1=="all-sweep"||$1=="all"||$1=="all-interleave"||$1=="smt"{
          if(!h){print "| 方式 | 线程数 | Copy | Scale | Add | Triad | 效率 |"; print "|---|---:|---:|---:|---:|---:|---:|"; h=1}
          lab = ($1=="all-interleave") ? "numactl --interleave=all" : (($1=="smt") ? "超线程: 全部逻辑核" : "默认 (first-touch)")
          printf "| %s | %s | %.1f | %.1f | %.1f | %.1f | %s |\n",lab,$4,$6,$7,$8,$9,($12==""?"-":$12 "%")
        }' "$csv"
      echo
    fi

    echo "## 自动判定"
    echo
    awk -F, -v first="$first" '
      NR==1{next}
      { split($10,vv,"/"); if(vv[1]!=vv[2]) bad[++nb]=$1 " 节点" $2 "→" $3 " 线程" $4 }
      $1=="local"{ lt[$2]=$9; ln[++nl]=$2 }
      ($1=="local"||$1=="all") && $12!=""{ ef[$1 ":" $2]=$12+0 }
      $1=="cross"{ cs+=$9; cc++ }
      $1=="all"{ al=$9 }
      $1=="all-interleave"{ il=$9 }
      $1=="smt"{ sm=$9 }
      ($1=="sweep"||$1=="local") && $2==first{ ns++; tt[ns]=$4; vs[ns]=$9; if($9>mx)mx=$9 }
      END{
        # 1 校验
        if(nb>0){ s=""; for(i=1;i<=nb;i++) s=s (i>1?"; ":"") bad[i]; printf "- [注意] 以下测试未通过 STREAM 校验 (Solution Validates): %s\n", s }
        else print "- [OK] 所有测试均通过 STREAM 结果校验。"

        # 2 节点间差异
        if(nl>=2){
          mn=1e18; mxl=0
          for(i=1;i<=nl;i++){ v=lt[ln[i]]; if(v<mn){mn=v;nmn=ln[i]} if(v>mxl){mxl=v;nmx=ln[i]} }
          d=(mxl-mn)/mxl*100
          if(d>10) printf "- [注意] 各节点本地带宽差异 %.1f%% (最高节点%s %.1f GB/s,最低节点%s %.1f GB/s):检查该节点 DIMM 是否对称/插满/降频/故障。\n", d,nmx,mxl,nmn,mn
          else printf "- [OK] 各节点本地带宽一致,最大差异 %.1f%%。\n", d
        }

        # 3 效率
        ne=0; emin=1e9; emax=0
        for(k in ef){ ne++; if(ef[k]<emin)emin=ef[k]; if(ef[k]>emax)emax=ef[k] }
        if(ne>0){
          if(emax>100) printf "- [注意] Triad 效率最高达 %.0f%%,超过理论值:数组可能仍被缓存命中,或 --channels/--mts 参数有误。\n", emax
          else if(emin<60) printf "- [注意] Triad 效率 %.0f%%~%.0f%%,低于 60%%:排查通道是否插满、DIMM 是否降频、是否绑核不均。\n", emin, emax
          else printf "- [OK] Triad 效率 %.0f%%~%.0f%% (满核本地/整机,通常 70%%~90%% 属正常)。\n", emin, emax
        } else print "- [提示] 未提供 --channels / --mts,未计算理论带宽效率。"

        # 4 带宽平台
        if(ns>=3){
          for(i=1;i<=ns;i++) if(vs[i]>=0.95*mx){pi=i;break}
          if(pi==ns) printf "- [提示] 节点%s 的带宽直到 %s 线程仍在增长,未见明显平台:通道数可能较多/核数偏少,或线程分布未覆盖所有内存控制器。\n", first, tt[ns]
          else printf "- [OK] 节点%s 带宽在 %s 线程附近出现平台,继续加线程无明显收益。\n", first, tt[pi]
        }

        # 5 跨节点
        if(cc>0 && nl>0){
          sl=0; for(i=1;i<=nl;i++) sl+=lt[ln[i]]
          al_=sl/nl; ac=cs/cc
          printf "- [提示] 跨节点 (远端) 平均 Triad %.1f GB/s,为本地平均 %.1f GB/s 的 %.0f%%。\n", ac, al_, ac/al_*100
        }

        # 6 整机
        if(nl>1){
          sl=0; for(i=1;i<=nl;i++) sl+=lt[ln[i]]
          if(al>0){
            r=al/sl*100
            if(r<80) printf "- [注意] 默认 (first-touch) 整机 Triad %.1f GB/s,仅为各节点本地之和 (%.1f) 的 %.0f%%:线程/内存分布不均或绑核异常。\n", al, sl, r
            else printf "- [OK] 默认整机 Triad %.1f GB/s,为各节点本地之和 (%.1f) 的 %.0f%%。\n", al, sl, r
          }
          if(il>0) printf "- [提示] numactl --interleave=all 整机 Triad %.1f GB/s,为各节点本地之和的 %.0f%%。\n", il, il/sl*100
        }

        # 7 超线程
        base = (al>0) ? al : (nl>0 ? lt[ln[1]] : 0)
        if(sm>0 && base>0){
          d=(sm-base)/base*100
          printf "- [提示] 开启全部逻辑核 (超线程) Triad %.1f GB/s,相对满物理核 %+.1f%% (±5%% 内属正常)。\n", sm, d
        }
      }' "$csv"
    echo
    echo "原始输出见 logs/,系统信息见 sysinfo.txt,数据见 results.csv。"
  } > "$md"
  return 0
}

if [[ -n $SUMMARIZE_ONLY ]]; then
  summarize "$SUMMARIZE_ONLY" && cat "$SUMMARIZE_ONLY/summary.md"
  exit $?
fi

# =============================================================================
# 以下为测试流程
# =============================================================================
[[ $(uname -s) == Linux ]] || die "仅支持 Linux"
[[ -r $SRC_DIR/stream.c ]] || die "找不到 $SRC_DIR/stream.c"
need "$CC_BIN" || die "未找到编译器 $CC_BIN (可用 CC=/path/to/gcc 指定)"
need lscpu || die "需要 lscpu"
is_uint "$REPEAT" && (( REPEAT >= 1 )) || die "--repeat 必须是正整数"
is_uint "$NTIMES" && (( NTIMES >= 2 )) || die "--ntimes 必须是 >= 2 的整数"
is_uint "$SIZE_MULT" && (( SIZE_MULT >= 1 )) || die "--size-mult 必须是正整数"
[[ -z $ELEMS_OVERRIDE ]] || is_uint "$ELEMS_OVERRIDE" || die "--elems 必须是正整数"
[[ -z $CHANNELS ]] || is_uint "$CHANNELS" || die "--channels 必须是正整数"
[[ -z $MTS ]] || is_uint "$MTS" || die "--mts 必须是正整数"

if (( QUICK )); then REPEAT=1; NTIMES=10; fi

ARCH=$(uname -m)
OUT="${OUT:-$SCRIPT_DIR/results/$(hostname)_$(date +%Y%m%d_%H%M%S)}"
mkdir -p "$OUT/logs" || die "无法创建结果目录 $OUT"
OUT="$(cd "$OUT" && pwd)"
LOGDIR="$OUT/logs"

# ----------------------------- 拓扑识别 --------------------------------------
detect_topology() {
  local topo
  topo=$(lscpu -p=CPU,CORE,SOCKET,NODE 2>/dev/null | grep -v '^#')
  if [[ -z $topo ]]; then
    local n i; n=$(nproc --all 2>/dev/null || echo 1)
    topo=$(for ((i=0;i<n;i++)); do echo "$i,$i,0,0"; done)
  fi
  NODE_IDS=(); NODE_PHYS=(); NODE_LOG=()
  local nid ph lg
  while read -r nid ph lg; do
    NODE_IDS+=("$nid"); NODE_PHYS+=("$ph"); NODE_LOG+=("$lg")
  done < <(echo "$topo" | awk -F, '
      { n=($4==""?0:$4); k=$3 ":" $2
        if(!((n,k) in seen)){ seen[n,k]=1; ph[n]++ }
        lg[n]++; nd[n]=1 }
      END{ for(n in nd) print n, ph[n], lg[n] }' | sort -n)
  SOCKETS=$(echo "$topo" | awk -F, '{s[$3]=1} END{print length(s)}')
  NNODES=${#NODE_IDS[@]}
  TOTAL_PHYS=0; TOTAL_LOG=0
  local i
  for ((i=0;i<NNODES;i++)); do
    TOTAL_PHYS=$((TOTAL_PHYS + NODE_PHYS[i]))
    TOTAL_LOG=$((TOTAL_LOG + NODE_LOG[i]))
  done
  TPC=$(( (TOTAL_LOG + TOTAL_PHYS/2) / TOTAL_PHYS ))
  (( TPC >= 1 )) || TPC=1
  CPU_MODEL=$(lscpu | awk -F: '/^Model name/{gsub(/^[ \t]+/,"",$2); print $2; exit}')
  [[ -n $CPU_MODEL ]] || CPU_MODEL="unknown"
}

# L3 总容量: 按 shared_cpu_list 去重后累加各实例
detect_l3() {
  L3_TOTAL_BYTES=0
  local d key sz v
  declare -A seen_l3=()
  for d in /sys/devices/system/cpu/cpu[0-9]*/cache/index*; do
    [[ -r $d/level && -r $d/size ]] || continue
    [[ $(<"$d/level") == 3 ]] || continue
    key=$(<"$d/shared_cpu_list" 2>/dev/null)
    [[ -n $key && -z ${seen_l3[$key]:-} ]] || continue
    seen_l3[$key]=1
    sz=$(<"$d/size")
    case $sz in
      *K) v=$(( ${sz%K} * 1024 )) ;;
      *M) v=$(( ${sz%M} * 1048576 )) ;;
      *G) v=$(( ${sz%G} * 1073741824 )) ;;
      *)  v=$sz ;;
    esac
    L3_TOTAL_BYTES=$((L3_TOTAL_BYTES + v))
  done
  if (( L3_TOTAL_BYTES == 0 )) && need getconf; then
    v=$(getconf LEVEL3_CACHE_SIZE 2>/dev/null || echo 0)
    is_uint "$v" && L3_TOTAL_BYTES=$(( v * SOCKETS ))
  fi
  L3_MB=$(( L3_TOTAL_BYTES / 1048576 ))
}

node_free_kb() {
  local f="/sys/devices/system/node/node$1/meminfo"
  if [[ -r $f ]]; then
    awk '/MemFree/{a=$4} /FilePages/{b=$4} END{print a+b}' "$f"
  else
    awk '/MemAvailable/{print $2}' /proc/meminfo
  fi
}

pick_size() {
  if [[ -n $ELEMS_OVERRIDE ]]; then
    ELEMS=$ELEMS_OVERRIDE
  else
    local need_el=$(( SIZE_MULT * L3_TOTAL_BYTES / 8 ))
    ELEMS=$(( need_el > MIN_ELEMS ? need_el : MIN_ELEMS ))
    if (( L3_TOTAL_BYTES == 0 )); then
      warn "未能读取 L3 容量,数组元素数使用下限 $MIN_ELEMS;缓存很大的 CPU 请用 --elems 手动指定。"
    fi
    local minkb=-1 kb n
    for n in "${NODE_IDS[@]}"; do
      kb=$(node_free_kb "$n"); is_uint "$kb" || continue
      if (( minkb < 0 || kb < minkb )); then minkb=$kb; fi
    done
    if (( minkb > 0 )); then
      local cap=$(( minkb * 1024 / 100 * MEM_FRAC / 24 ))
      if (( ELEMS > cap )); then
        warn "数组需 $((ELEMS*24/1048576)) MiB,超过最小节点可用内存的 ${MEM_FRAC}%,已缩小到 $cap 元素。"
        ELEMS=$cap
      fi
    fi
  fi
  ARRAY_MB=$(( ELEMS * 8 / 1048576 ))
  if (( L3_TOTAL_BYTES > 0 && ELEMS * 8 < 4 * L3_TOTAL_BYTES )); then
    warn "数组 (${ARRAY_MB} MiB) 小于 4 × L3 总容量 ($((L3_TOTAL_BYTES*4/1048576)) MiB),结果可能包含缓存命中而偏高。"
  fi
}

# ----------------------------- 系统信息 --------------------------------------
GOV_FILE=/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor
GOV_CHANGED=0; PREV_GOV=""

setup_governor() {
  GOV="n/a"
  [[ -r $GOV_FILE ]] && GOV=$(<"$GOV_FILE")
  if [[ $GOV != performance && $GOV != n/a ]]; then
    if (( SET_GOV )) && need cpupower && (( EUID == 0 )); then
      if cpupower frequency-set -g performance >/dev/null 2>&1; then
        PREV_GOV=$GOV; GOV_CHANGED=1; GOV="performance (原为 $PREV_GOV,结束后恢复)"
        log "已将调频策略设为 performance。"
      else
        warn "cpupower 设置失败,调频策略仍为 $GOV。"
      fi
    else
      warn "当前调频策略为 $GOV,建议改为 performance (或使用 --set-governor,需 root + cpupower)。"
    fi
  fi
  THP="n/a"
  if [[ -r /sys/kernel/mm/transparent_hugepage/enabled ]]; then
    THP=$(sed 's/.*\[\(.*\)\].*/\1/' /sys/kernel/mm/transparent_hugepage/enabled)
  fi
}

cleanup() {
  if (( GOV_CHANGED )) && [[ -n $PREV_GOV ]]; then
    cpupower frequency-set -g "$PREV_GOV" >/dev/null 2>&1 && log "已恢复调频策略: $PREV_GOV"
  fi
}
trap cleanup EXIT

collect_sysinfo() {
  {
    echo "== date ==";     date
    echo "== uname ==";    uname -a
    echo "== lscpu ==";    lscpu
    echo "== numactl -H =="; if need numactl; then numactl -H 2>&1; else echo "numactl 未安装"; fi
    echo "== governor ==";  echo "$GOV"
    echo "== THP ==";       echo "$THP"
    echo "== SMT active =="; cat /sys/devices/system/cpu/smt/active 2>/dev/null || echo "n/a"
    echo "== compiler =="; "$CC_BIN" --version | head -1
    echo "== free -m =="; free -m
  } > "$OUT/sysinfo.txt" 2>&1

  DIMM_POP=""; MEM_SPEED_DETECTED=""
  if need dmidecode && (( EUID == 0 )); then
    dmidecode -t memory > "$OUT/dmidecode_memory.txt" 2>&1
    DIMM_POP=$(grep -cE '^[[:space:]]+Size: [0-9]' "$OUT/dmidecode_memory.txt")
    local sp
    sp=$(grep -E 'Configured (Memory|Clock) Speed: [0-9]+' "$OUT/dmidecode_memory.txt" | awk '{print $(NF-1)}' | sort -u)
    if [[ $(echo "$sp" | grep -c .) -eq 1 ]]; then MEM_SPEED_DETECTED=$sp; fi
    log "dmidecode: 已安装 DIMM ${DIMM_POP} 条;配置速率: ${sp:-未知} MT/s (详见 dmidecode_memory.txt)"
  else
    log "提示: 以 root 运行可用 dmidecode 记录 DIMM 数量与实际配置速率。"
  fi
  if [[ -z $MTS && -n $MEM_SPEED_DETECTED ]]; then
    MTS=$MEM_SPEED_DETECTED
    log "内存速率取自 dmidecode: ${MTS} MT/s"
  fi
  THEORY_NODE_MBS=""
  if [[ -n $CHANNELS && -n $MTS ]]; then
    THEORY_NODE_MBS=$(( CHANNELS * MTS * 8 ))
  fi
}

# ----------------------------- 编译 ------------------------------------------
compile_stream() {
  BIN="$OUT/stream_bin"
  local archflags cms af cm
  case "$ARCH" in
    x86_64)        archflags=("-march=native" "") ;;
    aarch64|arm64) archflags=("-mcpu=native" "") ;;
    *)             archflags=("") ;;
  esac
  cms=("-mcmodel=medium" "-mcmodel=medium -no-pie" "-mcmodel=large" "-mcmodel=large -no-pie" "")
  : > "$OUT/compile.log"
  # 在结果目录里编译,避免在源码目录产生文件
  for af in "${archflags[@]}"; do
    for cm in "${cms[@]}"; do
      echo "### $CC_BIN -O3 $af -fopenmp $cm -DSTREAM_ARRAY_SIZE=$ELEMS -DNTIMES=$NTIMES" >> "$OUT/compile.log"
      # shellcheck disable=SC2086
      if "$CC_BIN" -O3 $af -fopenmp $cm -DSTREAM_ARRAY_SIZE="$ELEMS" -DNTIMES="$NTIMES" \
           "$SRC_DIR/stream.c" -o "$BIN" >> "$OUT/compile.log" 2>&1; then
        CFLAGS_USED="-O3 $af -fopenmp $cm"
        CFLAGS_USED="${CFLAGS_USED//  / }"
        return 0
      fi
    done
  done
  return 1
}

# ----------------------------- 测试计划 --------------------------------------
sweep_list() {   # $1 = 最大线程数
  local max=$1 list="" t out=""
  if [[ -n $THREADS_OVERRIDE ]]; then
    list="$THREADS_OVERRIDE"
  elif (( QUICK )); then
    list="1 $((max/2))"
  else
    t=1; while (( t < max )); do list+="$t "; t=$((t*2)); done
  fi
  for t in $list; do
    is_uint "$t" && (( t >= 1 && t < max )) && out+="$t "
  done
  echo $out $max | tr ' ' '\n' | sort -nu | tr '\n' ' '
}

build_plan() {
  PLAN=()
  local n0=${NODE_IDS[0]} p0=${NODE_PHYS[0]} t i j
  if (( HAVE_NUMACTL )); then
    for t in $(sweep_list "$p0"); do
      if (( t == p0 )); then PLAN+=("local|$n0|$n0|$t|cores|1")
      else                   PLAN+=("sweep|$n0|$n0|$t|cores|1"); fi
    done
    for ((i=1; i<NNODES; i++)); do
      PLAN+=("local|${NODE_IDS[i]}|${NODE_IDS[i]}|${NODE_PHYS[i]}|cores|1")
    done
    if (( NNODES > 1 && !NO_CROSS && !QUICK )); then
      for ((i=0; i<NNODES; i++)); do
        (( NNODES > 8 && i > 0 )) && continue
        for ((j=0; j<NNODES; j++)); do
          (( i == j )) && continue
          PLAN+=("cross|${NODE_IDS[i]}|${NODE_IDS[j]}|${NODE_PHYS[i]}|cores|0")
        done
      done
    fi
    (( NNODES > 1 )) && PLAN+=("all-interleave|-|-|$TOTAL_PHYS|cores|$NNODES")
  fi
  if (( NNODES > 1 || !HAVE_NUMACTL )); then
    for t in $(sweep_list "$TOTAL_PHYS"); do
      if (( t == TOTAL_PHYS )); then PLAN+=("all|-|-|$t|cores|$NNODES")
      else                           PLAN+=("all-sweep|-|-|$t|cores|$NNODES"); fi
    done
  fi
  if (( TPC > 1 && !NO_SMT && !QUICK )); then
    PLAN+=("smt|-|-|$TOTAL_LOG|threads|$NNODES")
  fi
}

# ----------------------------- 执行单个配置 ----------------------------------
CASE_NO=0
run_case() {   # mode cpu_node mem_node threads places theory_mult
  local mode=$1 cn=$2 mn=$3 thr=$4 places=$5 tm=$6
  local prefix=()
  case $mode in
    sweep|local|cross) (( HAVE_NUMACTL )) && prefix=(numactl --cpunodebind="$cn" --membind="$mn") ;;
    all-interleave)    prefix=(numactl --interleave=all) ;;
  esac
  CASE_NO=$((CASE_NO+1))
  local tag="${mode}_c${cn}_m${mn}_t${thr}"
  local rf="$LOGDIR/$tag.parsed" r lf
  : > "$rf"
  for ((r=1; r<=REPEAT; r++)); do
    lf="$LOGDIR/${tag}_r$r.log"
    OMP_NUM_THREADS=$thr OMP_PROC_BIND=spread OMP_PLACES=$places \
      ${prefix[@]+"${prefix[@]}"} "$BIN" > "$lf" 2>&1
    awk '/^Copy:/{c=$2} /^Scale:/{s=$2} /^Add:/{a=$2} /^Triad:/{t=$2} /Solution Validates/{v=1}
         END{printf "%s %s %s %s %d\n", c+0,s+0,a+0,t+0,v+0}' "$lf" >> "$rf"
  done
  local agg c s a t v theory="" eff=""
  agg=$(awk '{ if($1>c)c=$1; if($2>s)s=$2; if($3>a)a=$3; if($4>t)t=$4; v+=$5; n++ }
             END{printf "%.3f,%.3f,%.3f,%.3f,%d/%d", c/1000,s/1000,a/1000,t/1000,v,n}' "$rf")
  IFS=, read -r c s a t v <<< "$agg"
  if [[ -n $THEORY_NODE_MBS && $tm != 0 ]]; then
    theory=$(awk -v th="$THEORY_NODE_MBS" -v m="$tm" 'BEGIN{printf "%.1f", th*m/1000}')
    eff=$(awk -v t="$t" -v th="$theory" 'BEGIN{printf "%.1f", t/th*100}')
  fi
  echo "$mode,$cn,$mn,$thr,$places,$c,$s,$a,$t,$v,$theory,$eff" >> "$OUT/results.csv"
  printf '[%2d/%d] %-14s cpu=%-2s mem=%-2s 线程=%-4s Triad=%9.1f GB/s  校验=%s%s\n' \
    "$CASE_NO" "${#PLAN[@]}" "$mode" "$cn" "$mn" "$thr" "$t" "$v" "${eff:+  效率=${eff}%}"
}

write_meta() {
  {
    printf 'HOST=%q\n' "$(hostname)"
    printf 'DATE=%q\n' "$(date '+%F %T')"
    printf 'ARCH=%q\n' "$ARCH"
    printf 'CPU_MODEL=%q\n' "$CPU_MODEL"
    printf 'SOCKETS=%q\n' "$SOCKETS"
    printf 'NNODES=%q\n' "$NNODES"
    printf 'NODES=%q\n' "${NODE_IDS[*]}"
    printf 'NODE_PHYS=%q\n' "${NODE_PHYS[*]}"
    printf 'TOTAL_PHYS=%q\n' "$TOTAL_PHYS"
    printf 'TOTAL_LOG=%q\n' "$TOTAL_LOG"
    printf 'TPC=%q\n' "$TPC"
    printf 'L3_MB=%q\n' "$L3_MB"
    printf 'ELEMS=%q\n' "$ELEMS"
    printf 'ARRAY_MB=%q\n' "$ARRAY_MB"
    printf 'NTIMES=%q\n' "$NTIMES"
    printf 'REPEAT=%q\n' "$REPEAT"
    printf 'CHANNELS=%q\n' "$CHANNELS"
    printf 'MTS=%q\n' "$MTS"
    printf 'THEORY_NODE_MBS=%q\n' "$THEORY_NODE_MBS"
    printf 'GOV=%q\n' "$GOV"
    printf 'THP=%q\n' "$THP"
    printf 'CFLAGS_USED=%q\n' "$CFLAGS_USED"
  } > "$OUT/meta.env"
}

# =============================== 主流程 =======================================
detect_topology
detect_l3
setup_governor
collect_sysinfo
pick_size

HAVE_NUMACTL=0
if need numactl; then
  if numactl --cpunodebind="${NODE_IDS[0]}" --membind="${NODE_IDS[0]}" true >/dev/null 2>&1; then
    HAVE_NUMACTL=1
  else
    warn "numactl 无法绑定 NUMA 节点 (容器/虚拟机或权限受限),将跳过绑定类测试。"
  fi
else
  warn "未安装 numactl,将跳过节点绑定、跨节点和交错测试 (apt install numactl / yum install numactl)。"
fi

log "拓扑: ${SOCKETS} 路, ${NNODES} 个 NUMA 节点, ${TOTAL_PHYS} 物理核 / ${TOTAL_LOG} 逻辑核; L3 总计 ${L3_MB} MiB"
log "数组: ${ELEMS} 元素 (每个 ${ARRAY_MB} MiB, 共 3 个); NTIMES=${NTIMES}, 重复=${REPEAT}"

log "编译 STREAM ..."
CFLAGS_USED=""
compile_stream || { tail -n 20 "$OUT/compile.log" >&2; die "编译失败,详见 $OUT/compile.log (需要支持 OpenMP 的 gcc)"; }
log "编译参数: $CFLAGS_USED"

build_plan
write_meta
echo "mode,cpu_node,mem_node,threads,places,copy_GBs,scale_GBs,add_GBs,triad_GBs,valid,theory_GBs,eff_pct" > "$OUT/results.csv"

on_interrupt() {
  echo; warn "收到中断,根据已完成的测试生成汇总。"
  summarize "$OUT" && echo "部分结果: $OUT/summary.md"
  exit 130
}
trap on_interrupt INT TERM

log "共 ${#PLAN[@]} 个测试配置,每个重复 ${REPEAT} 次。测试期间请勿运行其他负载。"
log

for spec in "${PLAN[@]}"; do
  IFS='|' read -r m_mode m_cn m_mn m_thr m_places m_tm <<< "$spec"
  run_case "$m_mode" "$m_cn" "$m_mn" "$m_thr" "$m_places" "$m_tm"
done

summarize "$OUT" || die "生成汇总失败"
log
cat "$OUT/summary.md"
log
log "结果目录: $OUT"

STREAM_RUNNER
bash "$work/bench.sh" --out "/root/results/$(hostname)_$(date +%Y%m%d_%H%M%S)" "$@"

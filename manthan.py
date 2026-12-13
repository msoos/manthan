#!/usr/bin/env python
# -*- coding: utf-8 -*-
'''
Copyright (C) 2021 Priyanka Golia, Subhajit Roy, and Kuldeep Meel

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in
all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN
THE SOFTWARE.
'''

from __future__ import print_function
import sys
import os
import configparser
import math
import random
import argparse
import copy
import tempfile
import shutil
from src import runtime_env  # noqa: F401
from src.tempfiles import temp_path
import numpy as np
from numpy import count_nonzero
from sklearn import tree
import collections
import subprocess as subprocess
import time
import networkx as nx
from src.logging_utils import cprint
from pathlib import Path
import re
config = configparser.ConfigParser()
config.read("manthan_dependencies.cfg")
if config.has_option("ITP-Path", "itp_path"):
    sys.path.append(config["ITP-Path"]["itp_path"])

from src.DefinabilityChecker import DefinabilityChecker
from dependencies.rc2 import RC2Stratified
from pysat.formula import WCNF

from collections import OrderedDict


from src.convert_verilog import convert_verilog
from src.preprocess import *
from src.callUnique import unique_function
from src.createSkolem import *
from src.selfsub import selfsubstitute, y_dependents
from src.generateSamples import *
from src.candidateSkolem import *
from src.repair import *


def _apply_unates_to_qdimacs(qdimacs_list, PosUnate, NegUnate):
    if not PosUnate and not NegUnate:
        return qdimacs_list, False
    assignment = {var: True for var in PosUnate}
    assignment.update({var: False for var in NegUnate})
    new_list = []
    for clause in qdimacs_list:
        satisfied = False
        reduced = []
        for lit in clause:
            var = abs(int(lit))
            val = int(lit) > 0
            if var in assignment:
                if assignment[var] == val:
                    satisfied = True
                    break
                continue
            reduced.append(lit)
        if satisfied:
            continue
        if not reduced:
            return [], True
        new_list.append(reduced)
    return new_list, False


def _write_qdimacs_with_prefix(inputfile, qdimacs_list, output_path, Xvar, Yvar):
    prefix_lines = ["a %s 0" % " ".join(map(str, Xvar)), "e %s 0" % " ".join(map(str, Yvar))]
    # the prefix may name vars that no clause has left: they must stay within the header
    maxvar = max([0] + list(Xvar) + list(Yvar) + [abs(lit) for clause in qdimacs_list for lit in clause])
    with open(output_path, "w") as f:
        f.write("p cnf %d %d\n" % (maxvar, len(qdimacs_list)))
        for line in prefix_lines:
            f.write(line + "\n")
        for clause in qdimacs_list:
            f.write(" ".join(str(lit) for lit in clause) + " 0\n")


def _write_samples(samples, output_path):
    arr = np.asarray(samples, dtype=np.uint8)
    if arr.ndim == 1:
        arr = arr.reshape(1, -1)
    with open(output_path, "w") as f:
        for row in arr:
            f.write(" ".join(str(int(v)) for v in row) + "\n")


def _non_selfsub_fallback_candidates(YvarOrder, Unates, UniqueVars, selfsub_wires, blocked_candidates, limit=1):
    """Pick unresolved, directly-repairable Y vars to avoid all-selfsub dead-ends."""
    unate_set = set(int(v) for v in Unates)
    unique_set = set(int(v) for v in UniqueVars)
    selfsub_set = set(int(v) for v in (selfsub_wires.keys() if selfsub_wires else []))
    blocked_set = set(int(v) for v in blocked_candidates)
    out = []
    for y in YvarOrder:
        y = int(y)
        if y in unate_set or y in unique_set or y in selfsub_set or y in blocked_set:
            continue
        out.append(y)
        if len(out) >= max(1, int(limit)):
            break
    return out



def selfsub_readers(skolem_path, Yvar, ind, selfsub):
    # A selfsub module reads Y vars that later selfsubs moved ahead of it in YvarOrder. When the
    # fallback re-enables direct repair of a selfsub var, its beta must not read those back.
    return {int(y): y_dependents(skolem_path, Yvar, int(y)) for y in ind if int(y) in selfsub}


def _unique_in_child(qdimacs_list, Xvar, Yvar, dg, Unates):
    # avy/minisat abort() on some inputs (proof validation asserts): a crash must not take manthan down
    import pickle
    sys.stdout.flush()
    rfd, wfd = os.pipe()
    pid = os.fork()
    if pid == 0:
        os.close(rfd)
        # any exit but os._exit runs atexit, which deletes the parent's run temp dir
        try:
            try:
                # fault injection for the fuzzer: itp throws here when it runs out of memory
                fault = os.environ.get("MANTHAN_UNIQUE_FAULT")
                if fault == "raise":
                    raise RuntimeError("injected unique fault")
                if fault == "exit":
                    sys.exit(3)
                if fault == "abort":
                    os.abort()
                res = unique_function(qdimacs_list, Xvar, Yvar, dg, Unates)
                data = pickle.dumps(("ok", res[0], res[1], dg))
            except BaseException as e:
                data = pickle.dumps(("err", "%s: %s" % (type(e).__name__, e)))
            with os.fdopen(wfd, "wb") as w:
                w.write(data)
            sys.stdout.flush()
        finally:
            os._exit(0)
    os.close(wfd)
    with os.fdopen(rfd, "rb") as r:
        data = r.read()
    _, status = os.waitpid(pid, 0)
    if data and os.WIFEXITED(status) and os.WEXITSTATUS(status) == 0:
        res = pickle.loads(data)
        if res[0] == "ok":
            return res[1], res[2], res[3]
        reason = res[1]
    elif os.WIFSIGNALED(status):
        reason = "crashed with signal %d" % os.WTERMSIG(status)
    else:
        reason = "exit status %d" % os.WEXITSTATUS(status)
    cprint("c [manthan] unique extraction failed (%s), continuing without unique definitions" % reason)
    return [], "", nx.DiGraph()

def manthan():
    cprint("c [manthan] parsing")
    start_time = time.time()
    status = "finished"
    def finish(status):
        global FINAL_STATUS
        FINAL_STATUS = status
        cprint("c [manthan] %s" % (status))
    Xvar, Yvar, qdimacs_list = parse(args.input)

    cprint("c [manthan] count X variables", len(Xvar))
    cprint("c [manthan] count Y variables", len(Yvar))

    input_name = Path(args.input).name
    if input_name.endswith(".qdimacs"):
        output_stem = input_name[:-8]
    else:
        output_stem = Path(input_name).stem
    output_path = args.output or f"{output_stem}_skolem.v"
    temp_stem = re.sub(r"[^A-Za-z0-9_-]+", "_", output_stem).strip("_") or "manthan"
    last_errorformula_path = os.path.abspath(temp_stem + "_errorformula_last.v")

    cnffile_name = temp_path(temp_stem + ".cnf")
    qdimacs_path = args.input

    if args.preprocess == 1:
        cprint("c [manthan] preprocessing: finding unates (constant functions)")
        start_t = time.time()
        if getattr(args, "debug_keep", False):
            preprocess_qdimacs_path = os.path.abspath(temp_stem + "_preprocess.qdimacs")
            shutil.copyfile(args.input, preprocess_qdimacs_path)
            if getattr(args, "verbose", 0) >= 1:
                cprint("c [manthan] saved preprocess qdimacs:", preprocess_qdimacs_path)
        if len(Yvar) < 20000:
            PosUnate, NegUnate = preprocess(args.input)
        else:
            cprint("c [manthan] too many Y variables, let us proceed with Unique extraction")
            PosUnate = []
            NegUnate = []
        end_t = time.time()
        if args.verbose:
            cprint("c [manthan] count of positive unates", len(PosUnate))
            cprint("c [manthan] count of negative unates", len(NegUnate))
            if args.verbose >= 2:
                cprint("c [manthan] positive unates", PosUnate)
                cprint("c [manthan] negative unates", NegUnate)

        Unates = PosUnate + NegUnate
        if Unates and args.apply_unates == 1:
            orig_qdimacs_list = qdimacs_list
            qdimacs_list, unsat = _apply_unates_to_qdimacs(
                qdimacs_list, PosUnate, NegUnate)
            if unsat:
                from pysat.solvers import Solver as _Solver
                with _Solver(name="cadical195", bootstrap_with=[list(map(int, c)) for c in orig_qdimacs_list]) as _s:
                    if _s.solve():
                        cprint("c [manthan] error --- unate substitution produced empty clause on a satisfiable formula: wrong unates")
                        finish("failed")
                        return
                cprint("c [manthan] formula is UNSAT, any function works: writing constants")
                skolemfunction_preprocess(Xvar, Yvar, PosUnate, [y for y in Yvar if y not in PosUnate],
                                          [], '', temp_stem, output_path)
                finish("finished")
                return
            # Keep unates fixed via unit clauses to preserve CNF clause counts/semantics.
            for yvar in PosUnate:
                qdimacs_list.append([int(yvar)])
            for yvar in NegUnate:
                qdimacs_list.append([-int(yvar)])
            qdimacs_path = temp_path(temp_stem + "_unates.qdimacs")
            _write_qdimacs_with_prefix(args.input, qdimacs_list, qdimacs_path, Xvar, Yvar)
            if getattr(args, "debug_keep", False):
                keep_path = os.path.abspath(temp_stem + "_unates.qdimacs")
                shutil.copyfile(qdimacs_path, keep_path)
                if getattr(args, "verbose", 0) >= 1:
                    cprint("c [manthan] saved unate-substituted qdimacs:", keep_path)
        elif Unates and args.apply_unates == 0:
            if args.verbose:
                cprint("c [manthan] unates detected; substitution disabled (--apply-unates=0)")

    else:
        Unates = []
        PosUnate = []
        NegUnate = []
        cprint("c [manthan] preprocessing is disabled. To do preprocessing, please use --preprocess=1")

    cnfcontent = convertcnf(qdimacs_path, cnffile_name)
    cnfcontent = cnfcontent.strip("\n") + "\n"

    if len(Unates) == len(Yvar):
        cprint("c [manthan] positive unates", PosUnate)
        cprint("c [manthan] negative unates", NegUnate)
        cprint("c [manthan] all Y variables are unates and have constant functions")
        skolemfunction_preprocess(
            Xvar, Yvar, PosUnate, NegUnate, [], '', temp_stem, output_path)
        finish("finished")
        return

    dg = nx.DiGraph()  # dag to handle dependencies

    if args.unique == 1:
        cprint("c [manthan] finding uniquely defined functions")
        start_t = time.time()
        UniqueVars, UniqueDef, dg = _unique_in_child(qdimacs_list, Xvar, Yvar, dg, Unates)
        cprint("c [manthan] count of uniquely defined variables", len(UniqueVars))
        if args.verbose >= 2:
            cprint("c [manthan] uniquely defined variables", UniqueVars)
    else:
        UniqueVars = []
        UniqueDef = ''
        cprint("c [manthan] finding unique function is disabled. To find unique functions please use --unique")

    if len(Unates) + len(UniqueVars) == len(Yvar):
        cprint("c [manthan] all Y variables are either unate or unique")
        cprint("c [manthan] found functions for all Y variables")
        if args.preprocess == 1:
            skolemfunction_preprocess(
                Xvar, Yvar, PosUnate, NegUnate, UniqueVars, UniqueDef, temp_stem, output_path)
        else:
            skolemfunction_preprocess(
                Xvar, Yvar, [], [], UniqueVars, UniqueDef, temp_stem, output_path)
        finish("finished")
        return

    # we need verilog file for repairing the candidates, hence first let us convert the qdimacs to verilog
    cprint("c [manthan] parsing and converting to verilog")
    verilogformula, dg, ng = convert_verilog(qdimacs_path, args.multiclass == 1, dg)
    use_bus_ports = "v_bus0" in verilogformula

    imported_candidates = {}
    imported_vars = set()
    if args.candidate_skolem:
        y_candidates = set(Yvar) - set(UniqueVars) - set(PosUnate) - set(NegUnate)
        try:
            # Import before sampling so we can skip learning these variables.
            imported_candidates = loadCandidateSkfFromVerilog(
                args.candidate_skolem, allowed_vars=y_candidates, verbose=max(1, args.verbose))
        except Exception as exc:
            cprint("c [manthan] error --- failed to load candidate skolem file:", args.candidate_skolem)
            cprint("c [manthan] reason:", str(exc))
            finish("failed")
            return
        imported_vars = set(imported_candidates.keys())
        if imported_candidates:
            cprint("c [manthan] imported candidate functions for %s Y variables from %s" % (
                len(imported_candidates), args.candidate_skolem))
            if args.verbose >= 2:
                cprint("c [manthan] imported candidate Y variables:", sorted(imported_candidates.keys()))
        else:
            cprint("c [manthan] warning: no usable candidate functions found in", args.candidate_skolem)

    unresolved_y = set(Yvar) - set(UniqueVars) - set(PosUnate) - set(NegUnate)
    imported_covers_all = bool(unresolved_y) and unresolved_y.issubset(imported_vars)

    if imported_covers_all:
        cprint(
            "c [manthan] imported candidates cover all unresolved Y variables (%s); "
            "skipping sample generation and candidate learning" % len(unresolved_y)
        )
        candidateSkf = dict(imported_candidates)
        for var in PosUnate:
            candidateSkf[var] = " 1 "
        for var in NegUnate:
            candidateSkf[var] = " 0 "
    elif args.startfn != "learn":
        cprint("c [manthan] --startfn %s: no sampling or learning, every candidate starts as constant %s"
               % (args.startfn, args.startfn))
        candidateSkf = dict(imported_candidates)
        for var in unresolved_y:
            if var not in candidateSkf:
                candidateSkf[var] = " %s " % args.startfn
        for var in PosUnate:
            candidateSkf[var] = " 1 "
        for var in NegUnate:
            candidateSkf[var] = " 0 "
    else:
        start_t = time.time()

        sampling_cnf = cnfcontent
        if not args.maxsamples:
            if len(Xvar) > 4000:
                num_samples = 1000
            if (len(Xvar) > 1200) and (len(Xvar) <= 4000):
                num_samples = 5000
            if len(Xvar) <= 1200:
                num_samples = 10000
        else:
            num_samples = args.maxsamples

        if args.weighted:
            sampling_weights_y_1 = ''
            sampling_weights_y_0 = ''
            for xvar in Xvar:
                sampling_cnf += "w %s 0.5\n" % (xvar)
            for yvar in Yvar:
                if yvar in UniqueVars:
                    sampling_cnf += "w %s 0.5\n" % (yvar)
                    continue
                if yvar in imported_vars:
                    continue
                if (yvar in PosUnate) or (yvar in NegUnate):
                    continue

                sampling_weights_y_1 += "w %s 0.9\n" % (yvar)
                sampling_weights_y_0 += "w %s 0.1\n" % (yvar)

            if args.adaptivesample:
                weighted_sampling_cnf = computeBias(
                    Xvar, Yvar, sampling_cnf, sampling_weights_y_1, sampling_weights_y_0, temp_stem, Unates + UniqueVars + list(imported_vars), args)
            else:
                weighted_sampling_cnf = sampling_cnf + sampling_weights_y_1

            cprint("c [manthan] generating weighted samples")
            samples = generatesample(
                args, num_samples, weighted_sampling_cnf, temp_stem, 1)
        else:
            cprint("c [manthan] generating uniform samples")
            samples = generatesample(
                args, num_samples, sampling_cnf, temp_stem, 0)

        actual_samples = samples.shape[0] if hasattr(samples, "shape") else len(samples)
        cprint("c [manthan] samples generated: %s (requested: %s)" % (actual_samples, num_samples))
        if args.samples_out:
            samples_out_path = os.path.abspath(args.samples_out)
            _write_samples(samples, samples_out_path)
            cprint("c [manthan] wrote samples to", samples_out_path)
        cprint("c [manthan] generated samples.. learning candidate functions")
        start_t = time.time()

        if actual_samples == 0:
            # no samples: fine only if F is UNSAT, where every function is a Skolem function
            from pysat.solvers import Solver as _Solver
            with _Solver(name="cadical195", bootstrap_with=[list(map(int, c)) for c in qdimacs_list]) as _s:
                if _s.solve():
                    cprint("c [manthan] error --- sampler returned no samples for a satisfiable formula")
                    finish("failed")
                    return
            cprint("c [manthan] formula is UNSAT, any function works: starting from constant 0")
            candidateSkf = dict(imported_candidates)
            for var in unresolved_y:
                candidateSkf.setdefault(var, " 0 ")
            for var in PosUnate:
                candidateSkf[var] = " 1 "
            for var in NegUnate:
                candidateSkf[var] = " 0 "
        else:
            candidateSkf, dg = learnCandidate(
                Xvar, Yvar, UniqueVars, PosUnate, NegUnate, samples, dg, ng, args, seed_candidates=imported_candidates)

    if imported_candidates:
        yset = set(Yvar)
        for yvar, expr in imported_candidates.items():
            # Ensure dependency graph reflects imported formulas.
            if yvar in dg:
                for dep in list(dg.successors(yvar)):
                    dg.remove_edge(yvar, dep)
            for dep in candidateYDeps(expr):
                if dep in yset and dep != yvar:
                    dg.add_edge(yvar, dep)

    missing = [y for y in Yvar if (y not in UniqueVars and y not in PosUnate and y not in NegUnate and y not in candidateSkf)]
    if missing:
        cprint("c [manthan] missing candidate functions for Y variables:", missing)
        raise RuntimeError("Missing candidate functions for some Y variables; see log for details.")

    if args.testflip and args.testflip > 0:
        flip_candidates = [y for y in Yvar if (y in candidateSkf and y not in UniqueVars and y not in PosUnate and y not in NegUnate)]
        rng = random.Random(args.seed)
        rng.shuffle(flip_candidates)
        flip_count = min(args.testflip, len(flip_candidates))
        flipped = flip_candidates[:flip_count]
        for y in flipped:
            expr = candidateSkf.get(y, "").strip()
            if not expr:
                expr = " 1 "
            candidateSkf[y] = " ~ ( %s ) " % expr
        if args.verbose:
            cprint("c [manthan] testflip enabled; flipped %s functions" % flip_count)

    YvarOrder = np.array(list(nx.topological_sort(dg)))

    assert(len(Yvar) == len(YvarOrder))

    createSkolem(candidateSkf, Xvar, Yvar, UniqueVars,
                 UniqueDef, temp_stem)

    if args.stop_after_learning:
        createSkolemfunction(temp_stem, Xvar, Yvar, output_path)
        cprint("c [manthan] stop-after-learning enabled; wrote learned candidates to", output_path)
        finish("finished")
        return

    error_content = createErrorFormula(Xvar, Yvar, UniqueVars, verilogformula)
    refine_var_log = {y: 0 for y in Yvar}
    selfsub = []
    selfsub_wires = {}
    selfsub_refused = {}
    selfsub_dir = temp_path("selfsub")

    # Unate unit clauses are already included in cnfcontent (via qdimacs rewrite),
    # so no extra clause-count adjustment is needed here.
    maxsatWt, maxsatcnf, cnfcontent = maxsatContent(
        cnfcontent, (len(Xvar)+len(Yvar)), 0)

    countRefine = 0
    blocked_candidates = set()

    start_t = time.time()

    while True:
        addSkolem(error_content, temp_stem, debug_keep=args.debug_keep, selfsub=selfsub, selfsub_dir=selfsub_dir)
        check, sigma, ret = verify(Xvar, Yvar, temp_stem, args.verbose or 0, args.debug_keep)
        if check != 0 and getattr(args, "debug_keep", False):
            errorformula = temp_path(temp_stem + "_errorformula.v")
            if args.debug_keep and not os.path.isfile(errorformula):
                errorformula = os.path.abspath(temp_stem + "_errorformula.v")
            if os.path.isfile(errorformula):
                shutil.copyfile(errorformula, last_errorformula_path)
                cprint("c [manthan] last successful error formula:", last_errorformula_path)
        if check == 0:
            errorformula = temp_path(temp_stem + "_errorformula.v")
            if args.debug_keep and not os.path.isfile(errorformula):
                errorformula = os.path.abspath(temp_stem + "_errorformula.v")
            cprint("c [manthan] error --- file_generation_cex failed to read error formula")
            cprint("c [manthan] errorformula:", errorformula)
            if not args.verbose:
                cprint("c [manthan] hint: rerun with --verb=1 to see ABC stderr")
            status = "failed"
            break
        if ret == 0:
            cprint("c [manthan] verification check UNSAT")
            cprint("c [manthan] no more repair needed")
            cprint("c [manthan] number of repairs needed to converge", countRefine)
            createSkolemfunction(temp_stem, Xvar, Yvar, output_path, selfsub=selfsub, selfsub_dir=selfsub_dir, formula_verilog=verilogformula)
            break
        if ret == 1:
            countRefine += 1
            if countRefine > args.maxrepairitr:
                cprint("c [manthan] number of maximum allowed repair iteration reached")
                status = "failed"
                break
            cprint("c [manthan] verification check is SAT, we have counterexample to fix")
            if args.verbose:
                cprint("c [manthan] number of repair", countRefine)
                cprint("c [manthan] finding candidates to repair using maxsat")

            repaircnf, maxsatcnfRepair = addXvaluation(
                cnfcontent, maxsatWt, maxsatcnf, sigma[0], Xvar)

            ind = callMaxsat(
                maxsatcnfRepair, sigma[2], UniqueVars, Unates, Yvar, YvarOrder, temp_stem, args.weightedmaxsat, args=args, selfsub=selfsub)
            if len(ind) > 0 and blocked_candidates:
                before = [int(v) for v in ind]
                ind = np.array([int(v) for v in ind if int(v) not in blocked_candidates], dtype=int)
                removed_blocked = sorted(set(before) - set(int(v) for v in ind))
                if removed_blocked and args.verbose:
                    cprint("c [manthan] filtered blocked candidates from maxsat:", removed_blocked)

            fallback_removed_selfsub = []
            if len(ind) == 0 and selfsub:
                if args.verbose:
                    cprint("c [manthan] no candidates from maxsat with selfsub; retrying without selfsub filter")
                ind = callMaxsat(
                    maxsatcnfRepair, sigma[2], UniqueVars, Unates, Yvar, YvarOrder, temp_stem, args.weightedmaxsat, args=args, selfsub=None)
                if len(ind) > 0 and blocked_candidates:
                    before = [int(v) for v in ind]
                    ind = np.array([int(v) for v in ind if int(v) not in blocked_candidates], dtype=int)
                    removed_blocked = sorted(set(before) - set(int(v) for v in ind))
                    if removed_blocked and args.verbose:
                        cprint("c [manthan] filtered blocked candidates from fallback:", removed_blocked)
                # Self-substituted variables are not directly repairable via beta updates.
                # If fallback returns only selfsub vars, keeping selfsub wiring causes a no-op loop.
                # Re-enable direct repair for those vars by dropping their selfsub wiring.
                if len(ind) > 0 and selfsub_wires:
                    filtered = [int(v) for v in ind if int(v) not in selfsub_wires]
                    removed = sorted(set(int(v) for v in ind) - set(filtered))
                    fallback_removed_selfsub = list(removed)
                    if removed:
                        if filtered:
                            if args.verbose:
                                cprint("c [manthan] filtered selfsub candidates from fallback:", removed)
                            ind = np.array(filtered, dtype=int)
                        else:
                            non_selfsub_ind = _non_selfsub_fallback_candidates(
                                YvarOrder, Unates, UniqueVars, selfsub_wires, blocked_candidates, limit=len(ind))
                            if non_selfsub_ind:
                                if args.verbose:
                                    cprint("c [manthan] only selfsub candidates returned; using non-selfsub fallback:", non_selfsub_ind)
                                ind = np.array(non_selfsub_ind, dtype=int)
                            else:
                                if args.verbose:
                                    cprint("c [manthan] only selfsub candidates returned; re-enabling direct repair for:", removed)
                                for y in removed:
                                    selfsub_wires.pop(y, None)
                                ind = np.array([int(v) for v in ind], dtype=int)
            if len(ind) == 0 and fallback_removed_selfsub:
                if args.verbose:
                    cprint("c [manthan] filtered fallback left no candidates; re-enabling direct repair for:", fallback_removed_selfsub)
                for y in fallback_removed_selfsub:
                    selfsub_wires.pop(y, None)
                ind = np.array(fallback_removed_selfsub, dtype=int)
            if len(ind) == 0 and blocked_candidates:
                if args.verbose:
                    cprint("c [manthan] no candidates after blocking; clearing blocked set and retrying")
                blocked_candidates.clear()
                continue
            if len(ind) == 0:
                if args.verbose:
                    cprint("c [manthan] no candidates returned by maxsat; trying rc2 fallback")
                ind = callRC2(maxsatcnfRepair,
                              sigma[2], UniqueVars, Unates, Yvar, YvarOrder, args, selfsub=selfsub)
                if len(ind) > 0 and blocked_candidates:
                    before = [int(v) for v in ind]
                    ind = np.array([int(v) for v in ind if int(v) not in blocked_candidates], dtype=int)
                    removed_blocked = sorted(set(before) - set(int(v) for v in ind))
                    if removed_blocked and args.verbose:
                        cprint("c [manthan] filtered blocked candidates from rc2 fallback:", removed_blocked)
                if len(ind) == 0 and selfsub:
                    ind = callRC2(maxsatcnfRepair,
                                  sigma[2], UniqueVars, Unates, Yvar, YvarOrder, args, selfsub=None)
                    if len(ind) > 0 and blocked_candidates:
                        before = [int(v) for v in ind]
                        ind = np.array([int(v) for v in ind if int(v) not in blocked_candidates], dtype=int)
                        removed_blocked = sorted(set(before) - set(int(v) for v in ind))
                        if removed_blocked and args.verbose:
                            cprint("c [manthan] filtered blocked candidates from rc2 fallback(no-selfsub):", removed_blocked)
                if len(ind) == 0:
                    non_selfsub_ind = _non_selfsub_fallback_candidates(
                        YvarOrder, Unates, UniqueVars, selfsub_wires, blocked_candidates, limit=1)
                    if non_selfsub_ind:
                        if args.verbose:
                            cprint("c [manthan] maxsat/rc2 empty; using non-selfsub fallback:", non_selfsub_ind)
                        ind = np.array(non_selfsub_ind, dtype=int)
                if len(ind) == 0:
                    cprint("c [manthan] no candidates returned by maxsat/rc2; stopping repair")
                    status = "failed"
                    break

            if args.verbose == 1:
                cprint("c [manthan] number of candidates undergoing repair iterations", len(ind))
            if args.verbose == 2:
                cprint("c [manthan] number of candidates undergoing repair iterations", len(ind))
                cprint("c [manthan] variables undergoing refinement", ind)

            lexflag, repairfunctions = repair(
                repaircnf, ind, Xvar, Yvar, YvarOrder, UniqueVars, Unates, sigma, temp_stem, args, args.lexmaxsat == 1,
                selfsub_readers(temp_path(temp_stem + "_skolem.v"), Yvar, ind, selfsub))

            if lexflag:
                cprint("c [manthan] calling rc2 to find another set of candidates to repair")
                ind = callRC2(maxsatcnfRepair,
                              sigma[2], UniqueVars, Unates, Yvar, YvarOrder, args, selfsub=selfsub)
                if len(ind) > 0 and blocked_candidates:
                    before = [int(v) for v in ind]
                    ind = np.array([int(v) for v in ind if int(v) not in blocked_candidates], dtype=int)
                    removed_blocked = sorted(set(before) - set(int(v) for v in ind))
                    if removed_blocked and args.verbose:
                        cprint("c [manthan] filtered blocked candidates from rc2:", removed_blocked)
                if len(ind) == 0:
                    if selfsub:
                        ind = callRC2(maxsatcnfRepair,
                                      sigma[2], UniqueVars, Unates, Yvar, YvarOrder, args, selfsub=None)
                        if len(ind) > 0 and blocked_candidates:
                            before = [int(v) for v in ind]
                            ind = np.array([int(v) for v in ind if int(v) not in blocked_candidates], dtype=int)
                            removed_blocked = sorted(set(before) - set(int(v) for v in ind))
                            if removed_blocked and args.verbose:
                                cprint("c [manthan] filtered blocked candidates from rc2(no-selfsub):", removed_blocked)
                if len(ind) == 0:
                    non_selfsub_ind = _non_selfsub_fallback_candidates(
                        YvarOrder, Unates, UniqueVars, selfsub_wires, blocked_candidates, limit=1)
                    if non_selfsub_ind:
                        if args.verbose:
                            cprint("c [manthan] rc2 empty; using non-selfsub fallback:", non_selfsub_ind)
                        ind = np.array(non_selfsub_ind, dtype=int)
                if len(ind) == 0:
                    cprint("c [manthan] no candidates returned by rc2/non-selfsub; stopping repair")
                    status = "failed"
                    break
                if args.verbose == 1:
                    cprint("c [manthan] number of candidates undergoing repair iterations", len(ind))
                lexflag, repairfunctions = repair(
                    repaircnf, ind, Xvar, Yvar, YvarOrder, UniqueVars, Unates, sigma, temp_stem, args, 0,
                    selfsub_readers(temp_path(temp_stem + "_skolem.v"), Yvar, ind, selfsub))
            if not repairfunctions:
                if len(ind) > 0:
                    newly_blocked = [int(v) for v in ind]
                    for y in newly_blocked:
                        blocked_candidates.add(y)
                        selfsub_wires.pop(y, None)
                    if args.verbose:
                        cprint("c [manthan] no repairs from current candidates; blocking and retrying:", sorted(set(newly_blocked)))
                    if len(blocked_candidates) < len(Yvar):
                        continue
                cprint("c [manthan] error --- no repairs produced; aborting")
                status = "failed"
                break
            updates_applied = updateSkolem(repairfunctions, countRefine,
                         sigma[2], temp_stem, Yvar, args, selfsub_wires=selfsub_wires)
            if updates_applied == 0:
                cprint("c [manthan] no skolem update applied for proposed repairs")
            for yvar in list(repairfunctions.keys()):
                refine_var_log[yvar] = refine_var_log.get(yvar, 0) + 1
                if (refine_var_log[yvar] > args.selfsubthres and yvar not in selfsub
                        and refine_var_log[yvar] >= 2 * selfsub_refused.get(yvar, 0)):
                    # selfsub makes yvar read every other Y: only sound if none of them reads yvar,
                    # and yvar must then come first so no later repair makes one read it
                    dependents = y_dependents(temp_path(temp_stem + "_skolem.v"), Yvar, yvar) - set(selfsub)
                    if dependents:
                        selfsub_refused[yvar] = refine_var_log[yvar]
                        if args.verbose:
                            cprint("c [manthan] no selfsub for %s: would form a cycle through %s"
                                   % (yvar, sorted(dependents)[:10]))
                        continue
                    YvarOrder = np.concatenate(([yvar], YvarOrder[YvarOrder != yvar]))
                    if len(selfsub) == 0:
                        os.makedirs(selfsub_dir, exist_ok=True)
                    selfsub.append(yvar)
                    if len(selfsub) > 2 and args.verbose:
                        cprint("c [manthan] selfsub size > 2:", len(selfsub))
                    selfsub_wires[yvar] = selfsubstitute(
                        Xvar, Yvar, yvar, selfsub, verilogformula, selfsub_dir)
    finish(status)


if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument('--seed', type=int, default=10, dest='seed')
    parser.add_argument('--verb', type=int, default=0, help="0 ,1 ,2", dest='verbose')
    parser.add_argument(
        '--gini', type=float, help="minimum impurity drop, default = 0.005", default=0.005, dest='gini')
    parser.add_argument(
        "--auto-gini",
        nargs="?",
        const=1,
        default=1,
        type=int,
        choices=[0, 1],
        help="auto-lower gini when labels are non-constant but prediction is constant: 1; disable: 0; default 1",
    )
    parser.add_argument('--weightedsampling', type=int, default=1,
                        help="weighted sampling: 1; uniform sampling: 0; default 1", dest='weighted')
    parser.add_argument('--maxrepairitr', type=int, default=5000,
                        help="maximum allowed repair iterations; default 5000", dest='maxrepairitr')
    parser.add_argument('--testflip', type=int, default=0,
                        help="test mode: flip N learned Skolem functions to measure recovery", dest='testflip')
    parser.add_argument('--selfsubthres', type=int, default=30,
                        help="self substitution threshold", dest='selfsubthres')
    parser.add_argument('--adaptivesample', type=int, default=0,
                        help="required --weighted to 1: to enable/disable adaptive weighted sampling ", dest='adaptivesample')
    parser.add_argument('--showtrees', type=int, default=0,
                        help="To see the decision trees: 1; default 0", dest='showtrees')
    parser.add_argument('--maxsamples', type=int,
                        help="samples used to learn", dest='maxsamples')
    parser.add_argument(
        "--preprocess",
        nargs="?",
        const=1,
        default=1,
        type=int,
        choices=[0, 1],
        help="enable preprocess: 1; disable: 0; default 1",
    )
    parser.add_argument(
        "--apply-unates",
        nargs="?",
        const=1,
        default=1,
        type=int,
        choices=[0, 1],
        help="substitute unates into the spec: 1; disable substitution: 0; default 1",
    )
    parser.add_argument(
        "--multiclass",
        nargs="?",
        const=1,
        default=0,
        type=int,
        choices=[0, 1],
        help="enable multiclass: 1; disable: 0; default 1",
    )
    parser.add_argument("--weightedmaxsat", action='store_true')
    parser.add_argument(
        "--lexmaxsat",
        nargs="?",
        const=1,
        default=1,
        type=int,
        choices=[0, 1],
        help="enable lexmaxsat: 1; disable: 0; default 1",
    )
    parser.add_argument("--hop", type=int, default=3, dest='hop')
    parser.add_argument("--clustersize", type=int,
                        default=8, dest='clustersize')
    parser.add_argument(
        "--unique",
        nargs="?",
        const=1,
        default=1,
        type=int,
        choices=[0, 1],
        help="enable unique: 1; disable: 0; default 1",
    )
    parser.add_argument("--itp-limit", type=int, default=100000,
                        help="interpolating solver conflict limit; -1 for no limit", dest='itp_limit')
    parser.add_argument("-o", "--output", help="output skolem verilog path")
    parser.add_argument(
        "--candidate-skolem",
        help="optional skolem verilog path to import candidate assignments (assign w<var> = ...) for a subset of Y",
    )
    parser.add_argument("--sample-mem-frac", type=float, default=0.7,
                        help="fraction of available memory to use for sample parsing (0 disables cap)")
    parser.add_argument(
        "--samples-out",
        help="optional path to dump generated samples (rows of 0/1 values)",
    )
    parser.add_argument("--debug-keep", action="store_true",
                        help="keep generated temp files for debugging")
    parser.add_argument(
        "--stop-after-learning",
        action="store_true",
        help="write learned candidate skolem and exit before verification/repair",
    )
    parser.add_argument("--startfn", choices=["learn", "0", "1"], default="learn",
                        help="initial candidates: learn them from samples (default), or constant 0/1 for all")
    parser.add_argument("input", help="input file")
    args = parser.parse_args()
    try:
        import src.InterpolatingSolver as InterpolatingSolver
        InterpolatingSolver.set_global_limit(args.itp_limit)
    except Exception:
        pass
    cprint("c [__main__] starting Manthan")
    FINAL_STATUS = None
    manthan()
    sys.exit(0 if FINAL_STATUS == "finished" else 1)

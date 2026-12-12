// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

package viper.silicon.tests

import org.scalatest.funsuite.AnyFunSuite
import viper.silicon.{Config, Map}
import viper.silicon.state.Identifier
import viper.silicon.state.terms._
import viper.silicon.state.utils.substituteSharedVariables
import viper.silicon.verifier.Verifier

class SharedPermissionSubstitutionTests extends AnyFunSuite {
  private def withStdioTerms(f: => Unit): Unit = {
    val previous = Verifier.config
    Verifier.config = new Config(Seq())
    try f finally Verifier.config = previous
  }

  private def variable(name: String, sort: Sort): Var = Var(Identifier(name), sort, false)

  test("instantiation preserves a shared permission remainder and substitutes simultaneously") {
    withStdioTerms {
      val p = variable("p", sorts.Perm)
      val q = variable("q", sorts.Perm)
      val r = variable("r", sorts.Perm)
      val observe = Fun(Identifier("observe"), Seq(sorts.Perm), sorts.Bool)
      val root = (1 to 30).foldLeft(p: Term) { (prev, _) => PermMinus(prev, PermMin(prev, r)) }
      val quantification = Forall(Seq(p, q), App(observe, Seq(root)), Nil, "permission-remainder")
      val rewritten = quantification.instantiate(Seq(q, p), preserveSharing = true)
      var remainder = rewritten.asInstanceOf[App].args.head
      for (_ <- 1 to 30) {
        val PermMinus(prior, PermMin(samePrior, _)) = remainder: @unchecked
        assert(prior eq samePrior)
        remainder = prior
      }
      assert(remainder eq q)
      val other = substituteSharedVariables(root, Map[Var, Term](p -> q))
      assert(other ne rewritten.asInstanceOf[App].args.head)
    }
  }

  test("substituting through shared parents does not join the identities of mutable heap aliases") {
    withStdioTerms {
      val ref = variable("ref", sorts.Ref)
      val other = variable("other", sorts.Ref)
      val heapSort = sorts.HeapSort(sorts.Int)
      val heap = variable("heap", heapSort)
      val update = HeapUpdate(heap, ref, IntLiteral(1))
      val wrap = Fun(Identifier("wrap"), Seq(heapSort), heapSort)
      val pair = Fun(Identifier("pair"), Seq(heapSort, heapSort), sorts.Snap)
      val parent = App(wrap, Seq(update))
      val root = App(pair, Seq(parent, parent))
      val replacements = Map[Var, Term](ref -> other)
      val result = substituteSharedVariables(root, replacements).asInstanceOf[App]
      assert(result == root.replace(replacements))
      val aliases = result.args.map(_.asInstanceOf[App].args.head.asInstanceOf[HeapUpdate])
      assert(aliases.head ne aliases(1))
      aliases.head.varRepr = Some(App(Fun(Identifier("alias"), Nil, heapSort), Nil))
      assert(aliases(1).varRepr.isEmpty)
    }
  }
}

@main def exec(inputPath: String) = {
  importCpg(inputPath)
  println("METHODS:")
  println(cpg.method.name.l)
  println("TYPES:")
  println(cpg.typeDecl.name.l)
}

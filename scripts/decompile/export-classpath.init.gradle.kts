import java.io.File

allprojects {
    afterEvaluate {
        if (project == rootProject) {
            tasks.register("exportDecompileClasspath") {
                doLast {
                    val rawOut = project.findProperty("classpathOut")?.toString()
                    val outFile = if (rawOut != null) {
                        val f = File(rawOut)
                        if (f.isAbsolute) f else project.file(rawOut)
                    } else {
                        File(project.layout.buildDirectory.get().asFile, "decompile-classpath.txt")
                    }
                    outFile.parentFile.mkdirs()
                    val cp = project.configurations.findByName("compileClasspath")
                    val lines = cp?.resolve()?.map { it.absolutePath } ?: emptyList()
                    outFile.writeText(lines.joinToString("\n") + "\n")
                    logger.lifecycle("Exported ${lines.size} classpath entries to ${outFile.absolutePath}")
                }
            }
        }
    }
}

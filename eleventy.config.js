import { HtmlBasePlugin } from "@11ty/eleventy";

const SECTIONS = ["igralnica", "prvi-koraki", "telovadnica", "delavnica"];

export default function (eleventyConfig) {
  eleventyConfig.addPlugin(HtmlBasePlugin);

  // Images and downloadable files (PDFs etc.) are copied as-is.
  eleventyConfig.addPassthroughCopy("src/images");
  eleventyConfig.addPassthroughCopy("src/s");
  eleventyConfig.addPassthroughCopy("src/css");
  eleventyConfig.addPassthroughCopy("src/CNAME");
  eleventyConfig.addPassthroughCopy({
    "node_modules/@fontsource/poppins/files/poppins-latin*-{300,500,600}-{normal,italic}.woff2": "fonts",
  });

  // One collection per section, newest first.
  for (const name of SECTIONS) {
    eleventyConfig.addCollection(name, (api) =>
      api.getFilteredByGlob(`src/${name}/*.md`).sort((a, b) => b.date - a.date)
    );
  }

  eleventyConfig.addFilter("slDate", (d) => {
    const date = new Date(d);
    return `${date.getUTCDate()}. ${date.getUTCMonth() + 1}. ${date.getUTCFullYear()}`;
  });
  eleventyConfig.addFilter("isoDate", (d) => new Date(d).toISOString().slice(0, 10));

  return {
    dir: { input: "src", output: "_site", includes: "_includes", data: "_data" },
    markdownTemplateEngine: false,
    htmlTemplateEngine: "njk",
    // Set PATH_PREFIX=/igrivaigralnica/ to preview on <user>.github.io/igrivaigralnica/
    pathPrefix: process.env.PATH_PREFIX || "/",
  };
}

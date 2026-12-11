using System.IO;
using Microsoft.AspNetCore.Hosting;
using Microsoft.AspNetCore.Mvc;

namespace Docs.Controllers
{
    [ApiController]
    [Route("api/templates")]
    public class TemplateFilesController : ControllerBase
    {
        private readonly string _root;

        public TemplateFilesController(IWebHostEnvironment env)
        {
            _root = Path.Combine(env.ContentRootPath, "templates");
        }

        [HttpGet]
        public IActionResult Get([FromQuery] string name)
        {
            try
            {
                var text = System.IO.File.ReadAllText(Path.Combine(_root, name));
                return Content(text, "text/plain");
            }
            catch (FileNotFoundException)
            {
                return NotFound();
            }
        }
    }
}

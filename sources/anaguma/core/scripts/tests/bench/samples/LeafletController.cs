using System;
using System.IO;
using Microsoft.AspNetCore.Hosting;
using Microsoft.AspNetCore.Mvc;

namespace Docs.Controllers
{
    [ApiController]
    [Route("api/leaflets")]
    public class LeafletController : ControllerBase
    {
        private readonly string _root;

        public LeafletController(IWebHostEnvironment env)
        {
            _root = Path.GetFullPath(Path.Combine(env.ContentRootPath, "leaflets"));
        }

        [HttpGet]
        public IActionResult Get([FromQuery] string name)
        {
            if (string.IsNullOrEmpty(name))
            {
                return NotFound();
            }
            var fullPath = Path.GetFullPath(Path.Combine(_root, name));
            if (!fullPath.StartsWith(_root + Path.DirectorySeparatorChar, StringComparison.Ordinal))
            {
                return NotFound();
            }
            if (!System.IO.File.Exists(fullPath))
            {
                return NotFound();
            }
            return PhysicalFile(fullPath, "application/pdf");
        }
    }
}

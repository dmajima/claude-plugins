using System.Text.Encodings.Web;
using Microsoft.AspNetCore.Html;
using Microsoft.AspNetCore.Mvc;

namespace Portal.Controllers
{
    public class BadgeController : Controller
    {
        private readonly HtmlEncoder _encoder;

        public BadgeController(HtmlEncoder encoder)
        {
            _encoder = encoder;
        }

        [HttpGet("/profile/badge")]
        public IActionResult Show([FromQuery] string label, [FromQuery] string level)
        {
            ViewData["Badge"] = BuildBadge(label ?? string.Empty, level ?? string.Empty);
            return View();
        }

        private IHtmlContent BuildBadge(string label, string level)
        {
            var css = level == "gold" ? "badge badge-gold" : "badge";
            return new HtmlString("<span class=\"" + css + "\">" + _encoder.Encode(label) + "</span>");
        }
    }
}

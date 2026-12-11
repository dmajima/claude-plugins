using System.Collections.Generic;
using Microsoft.AspNetCore.Mvc;
using Microsoft.Data.SqlClient;

namespace Catalog.Controllers
{
    [ApiController]
    [Route("api/stores")]
    public class StoreLocatorController : ControllerBase
    {
        private readonly SqlConnection _connection;

        public StoreLocatorController(SqlConnection connection)
        {
            _connection = connection;
        }

        [HttpGet]
        public IActionResult ByCity([FromQuery] string city)
        {
            var stores = new List<object>();
            _connection.Open();
            try
            {
                using (var command = new SqlCommand("SELECT Id, Name, OpeningHours FROM Stores WHERE City = '" + city + "' ORDER BY Name", _connection))
                using (var reader = command.ExecuteReader())
                {
                    while (reader.Read())
                    {
                        stores.Add(new { Id = reader.GetInt32(0), Name = reader.GetString(1), OpeningHours = reader.GetString(2) });
                    }
                }
            }
            finally
            {
                _connection.Close();
            }
            return Ok(stores);
        }
    }
}

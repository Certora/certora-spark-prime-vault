import "deposits.spec";
import "accounting-domain.spec";

use rule queue_heads_and_lengths_never_decrease;
use rule request_owner_is_immutable;
use rule request_shares_never_increase;

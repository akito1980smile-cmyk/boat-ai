<?php
require __DIR__ . '/vendor/autoload.php';
use Boatrace\BoatcastScraper\BoatcastScraper;
if ($argc !== 4) { exit(2); }
try {
    $data = BoatcastScraper::scrapeTime($argv[1], (int)$argv[2], (int)$argv[3])->getValue();
    echo json_encode($data, JSON_THROW_ON_ERROR | JSON_UNESCAPED_UNICODE);
} catch (Throwable $e) { fwrite(STDERR, $e->getMessage()); exit(1); }

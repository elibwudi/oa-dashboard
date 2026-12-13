param([switch] $Service)
$ErrorActionPreference = 'Stop'
$phase = 11
$connection = [System.Data.SqlClient.SqlConnection]::new()
try {
    if ($Service) {
        $cfg = [Console]::In.ReadToEnd() | ConvertFrom-Json
        $directory = $cfg.directory
        $phase = 15
        if ($cfg.secret) {
            $password = ConvertTo-SecureString $cfg.secret
        } else {
            $password = ConvertTo-SecureString $cfg.password -AsPlainText -Force
        }
        $encrypted = ConvertFrom-SecureString $password
        $password.MakeReadOnly()
        $phase = 11
        $settings = [System.Data.SqlClient.SqlConnectionStringBuilder]::new()
        $settings['Data Source'] = "tcp:$($cfg.host),$($cfg.port)"
        $settings['Initial Catalog'] = $cfg.database
        $settings['Connect Timeout'] = 12
        $settings['Application Name'] = 'OA Dashboard Reader'
        $settings['ApplicationIntent'] = [System.Data.SqlClient.ApplicationIntent]::ReadOnly
        $settings['Encrypt'] = $true
        $settings['TrustServerCertificate'] = $false
        $settings['Pooling'] = $false
        $connection.ConnectionString = $settings.ConnectionString
        $connection.Credential = [System.Data.SqlClient.SqlCredential]::new($cfg.username, $password)
    } else {
        $local = Get-Content -LiteralPath "$PSScriptRoot\..\settings.local.json" -Raw -Encoding UTF8 | ConvertFrom-Json
        $directory = (Get-Item -LiteralPath $local.data_dir -ErrorAction Stop).FullName
        $cutoff = [datetime]::ParseExact($local.backup_as_of, 'yyyy-MM-dd HH:mm:ss', [cultureinfo]::InvariantCulture)
        if ($local.localdb_instance -notmatch '^[a-zA-Z0-9_-]+$' -or !$local.localdb_database) {
            throw 'LocalDB instance and database must be configured.'
        }
        $settings = [System.Data.SqlClient.SqlConnectionStringBuilder]::new()
        $settings['Data Source'] = "(localdb)\$($local.localdb_instance)"
        $settings['Initial Catalog'] = $local.localdb_database
        $settings['Integrated Security'] = $true
        $settings['Connect Timeout'] = 40
        $connection.ConnectionString = $settings.ConnectionString
    }
    $connection.Open()
    $command = $connection.CreateCommand()
    if ($Service) {
        $phase = 13
        $command.CommandText = Get-Content -LiteralPath "$PSScriptRoot\check-access.sql" -Raw -Encoding UTF8
        $null = $command.ExecuteNonQuery()
        if (!$directory) {
            @{secret=$encrypted} | ConvertTo-Json -Compress
            return
        }
        $phase = 14
        $command.CommandText = 'SELECT SYSDATETIME()'
        $cutoff = $command.ExecuteScalar()
    } else {
        $command.CommandText = "IF DB_NAME() <> @expected OR ISNULL(SERVERPROPERTY('IsLocalDB'), 0) <> 1 THROW 50001, 'Expected local EKP snapshot', 1;"
        $command.Parameters.Add('@expected',[System.Data.SqlDbType]::NVarChar,128).Value = $local.localdb_database
        $null = $command.ExecuteNonQuery()
        $command.Parameters.Clear()
    }
    $command.Parameters.Add('@cutoff',[System.Data.SqlDbType]::DateTime2).Value = $cutoff
    $command.CommandTimeout = 600
    $command.CommandText = Get-Content -LiteralPath "$PSScriptRoot\snapshot.sql" -Raw -Encoding UTF8
    $reader = $command.ExecuteReader()
    foreach ($file in 'flows', 'work') {
        if ($file -eq 'work' -and !$reader.NextResult()) { throw 'Missing work items' }
        $writer = [System.IO.StreamWriter]::new("$directory\$file.csv.tmp", $false, [System.Text.UTF8Encoding]::new($false))
        $count = 0
        try {
            $fields = [object[]]::new($reader.FieldCount)
            while ($reader.Read()) {
                $null = $reader.GetValues($fields)
                for ($i = 0; $i -lt $fields.Length; $i++) {
                    $fields[$i] = '"' + ([string]$fields[$i]).Replace('"', '""') + '"'
                }
                $writer.WriteLine([string]::Join(',', $fields))
                $count++
            }
        } finally {
            $writer.Dispose()
        }
        if (!$count) { throw "Empty dataset: $file" }
        if (!$Service) { Write-Output "$file $count" }
    }
    foreach ($file in 'flows', 'work') {
        Move-Item -LiteralPath "$directory\$file.csv.tmp" -Destination "$directory\$file.csv" -Force
    }
    if ($Service) { @{as_of=$cutoff.ToString('yyyy-MM-dd HH:mm:ss')} | ConvertTo-Json -Compress }
} catch {
    if (!$Service) { throw }
    if ($_.Exception.GetBaseException().Number -eq 51012) { exit 12 }
    exit $phase
} finally {
    if ($reader) { $reader.Dispose() }
    $connection.Dispose()
}

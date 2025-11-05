"""
Connection health monitoring utilities.

This module provides monitoring and health check capabilities for database connections.
"""

import logging
import time
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
from dataclasses import dataclass
from services.snowflake_connector import SnowflakeConnector
from services.connection_factory import connection_factory


@dataclass
class ConnectionHealth:
    """Health status of a database connection."""
    connection_id: str
    is_healthy: bool
    last_check: datetime
    response_time_ms: float
    error_message: Optional[str] = None
    consecutive_failures: int = 0


@dataclass
class HealthCheckResult:
    """Result of a health check operation."""
    timestamp: datetime
    total_connections: int
    healthy_connections: int
    unhealthy_connections: int
    average_response_time_ms: float
    connection_details: List[ConnectionHealth]


class ConnectionMonitor:
    """
    Monitor for database connection health and performance.
    """
    
    def __init__(self, check_interval_seconds: int = 60):
        """
        Initialize connection monitor.
        
        Args:
            check_interval_seconds: Interval between health checks.
        """
        self.check_interval = check_interval_seconds
        self.logger = logging.getLogger(__name__)
        self._health_history: List[HealthCheckResult] = []
        self._max_history_size = 100
        self._monitoring_enabled = False
    
    def check_connection_health(self, connector: SnowflakeConnector, 
                               connection_id: str) -> ConnectionHealth:
        """
        Check health of a single connection.
        
        Args:
            connector: SnowflakeConnector to check.
            connection_id: Unique identifier for the connection.
            
        Returns:
            ConnectionHealth with status information.
        """
        start_time = time.time()
        
        try:
            # Test connection with a simple query
            is_healthy = connector.test_connection()
            response_time = (time.time() - start_time) * 1000  # Convert to milliseconds
            
            return ConnectionHealth(
                connection_id=connection_id,
                is_healthy=is_healthy,
                last_check=datetime.now(),
                response_time_ms=response_time,
                error_message=None if is_healthy else "Connection test failed",
                consecutive_failures=0 if is_healthy else 1
            )
            
        except Exception as e:
            response_time = (time.time() - start_time) * 1000
            self.logger.error(f"Health check failed for {connection_id}: {str(e)}")
            
            return ConnectionHealth(
                connection_id=connection_id,
                is_healthy=False,
                last_check=datetime.now(),
                response_time_ms=response_time,
                error_message=str(e),
                consecutive_failures=1
            )
    
    def check_all_connections(self) -> HealthCheckResult:
        """
        Check health of all managed connections.
        
        Returns:
            HealthCheckResult with overall status.
        """
        connection_status = connection_factory.get_all_connection_status()
        connection_healths = []
        
        for connection_id, status in connection_status.items():
            try:
                # Get connector for health check
                # Note: This is a simplified approach - in production, you might want
                # to maintain a registry of connectors for monitoring
                connector = connection_factory.create_snowflake_connector(pool_size=1)
                health = self.check_connection_health(connector, connection_id)
                connection_healths.append(health)
            except Exception as e:
                self.logger.error(f"Failed to check health for {connection_id}: {str(e)}")
                connection_healths.append(ConnectionHealth(
                    connection_id=connection_id,
                    is_healthy=False,
                    last_check=datetime.now(),
                    response_time_ms=0.0,
                    error_message=str(e),
                    consecutive_failures=1
                ))
        
        # Calculate summary statistics
        total_connections = len(connection_healths)
        healthy_connections = sum(1 for h in connection_healths if h.is_healthy)
        unhealthy_connections = total_connections - healthy_connections
        
        if connection_healths:
            avg_response_time = sum(h.response_time_ms for h in connection_healths) / len(connection_healths)
        else:
            avg_response_time = 0.0
        
        result = HealthCheckResult(
            timestamp=datetime.now(),
            total_connections=total_connections,
            healthy_connections=healthy_connections,
            unhealthy_connections=unhealthy_connections,
            average_response_time_ms=avg_response_time,
            connection_details=connection_healths
        )
        
        # Store in history
        self._add_to_history(result)
        
        return result
    
    def _add_to_history(self, result: HealthCheckResult) -> None:
        """
        Add health check result to history.
        
        Args:
            result: Health check result to add.
        """
        self._health_history.append(result)
        
        # Limit history size
        if len(self._health_history) > self._max_history_size:
            self._health_history.pop(0)
    
    def get_health_history(self, hours: int = 24) -> List[HealthCheckResult]:
        """
        Get health check history for the specified time period.
        
        Args:
            hours: Number of hours of history to return.
            
        Returns:
            List of health check results within the time period.
        """
        cutoff_time = datetime.now() - timedelta(hours=hours)
        return [result for result in self._health_history if result.timestamp >= cutoff_time]
    
    def get_connection_trends(self, connection_id: str, hours: int = 24) -> Dict[str, Any]:
        """
        Get health trends for a specific connection.
        
        Args:
            connection_id: Connection identifier.
            hours: Number of hours to analyze.
            
        Returns:
            Dictionary with trend information.
        """
        history = self.get_health_history(hours)
        connection_data = []
        
        for result in history:
            for health in result.connection_details:
                if health.connection_id == connection_id:
                    connection_data.append(health)
                    break
        
        if not connection_data:
            return {'error': f'No data found for connection {connection_id}'}
        
        # Calculate trends
        total_checks = len(connection_data)
        successful_checks = sum(1 for h in connection_data if h.is_healthy)
        success_rate = (successful_checks / total_checks) * 100 if total_checks > 0 else 0
        
        response_times = [h.response_time_ms for h in connection_data if h.is_healthy]
        avg_response_time = sum(response_times) / len(response_times) if response_times else 0
        
        return {
            'connection_id': connection_id,
            'total_checks': total_checks,
            'success_rate_percent': success_rate,
            'average_response_time_ms': avg_response_time,
            'last_check': connection_data[-1].last_check if connection_data else None,
            'is_currently_healthy': connection_data[-1].is_healthy if connection_data else False
        }
    
    def get_overall_health_summary(self) -> Dict[str, Any]:
        """
        Get overall health summary across all connections.
        
        Returns:
            Dictionary with overall health metrics.
        """
        if not self._health_history:
            return {'error': 'No health check data available'}
        
        latest_result = self._health_history[-1]
        
        # Calculate uptime percentage over last 24 hours
        recent_history = self.get_health_history(24)
        if recent_history:
            total_checks = sum(r.total_connections for r in recent_history)
            healthy_checks = sum(r.healthy_connections for r in recent_history)
            uptime_percentage = (healthy_checks / total_checks) * 100 if total_checks > 0 else 0
        else:
            uptime_percentage = 0
        
        return {
            'timestamp': latest_result.timestamp,
            'total_connections': latest_result.total_connections,
            'healthy_connections': latest_result.healthy_connections,
            'unhealthy_connections': latest_result.unhealthy_connections,
            'average_response_time_ms': latest_result.average_response_time_ms,
            'uptime_percentage_24h': uptime_percentage,
            'status': 'healthy' if latest_result.unhealthy_connections == 0 else 'degraded'
        }
    
    def start_monitoring(self) -> None:
        """Start continuous monitoring (placeholder for background monitoring)."""
        self._monitoring_enabled = True
        self.logger.info("Connection monitoring started")
    
    def stop_monitoring(self) -> None:
        """Stop continuous monitoring."""
        self._monitoring_enabled = False
        self.logger.info("Connection monitoring stopped")
    
    def is_monitoring_enabled(self) -> bool:
        """Check if monitoring is enabled."""
        return self._monitoring_enabled


# Global connection monitor instance
connection_monitor = ConnectionMonitor()


def check_all_connection_health() -> HealthCheckResult:
    """
    Check health of all connections using global monitor.
    
    Returns:
        HealthCheckResult with overall status.
    """
    return connection_monitor.check_all_connections()


def get_health_summary() -> Dict[str, Any]:
    """
    Get overall health summary.
    
    Returns:
        Dictionary with health metrics.
    """
    return connection_monitor.get_overall_health_summary()